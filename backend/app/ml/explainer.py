"""LLM-based root-cause explanation for anomalies."""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

logger = logging.getLogger(__name__)

PII_PATTERNS = [
    re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),  # SSN
    re.compile(r"\b\d{12}\b"),  # Aadhaar
    re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"),  # PAN
    re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE),  # email
    re.compile(r"\b(?:\+91[\s-]?)?\d{10}\b"),  # phone
    re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b"),  # card numbers
]


class LLMProvider(StrEnum):
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    OLLAMA = "ollama"


@dataclass
class Hypothesis:
    description: str
    confidence: float
    evidence: list[str]


@dataclass
class Explanation:
    summary: str
    hypotheses: list[Hypothesis]
    suggested_actions: list[str]
    tokens_used: int


def _strip_pii(text: str) -> str:
    """Remove PII patterns from text before sending to LLM."""
    result = text
    for pattern in PII_PATTERNS:
        result = pattern.sub("[REDACTED]", result)
    return result


def _build_prompt(
    anomaly_details: dict[str, Any],
    lineage_context: str | None = None,
    schema_diffs: list[dict] | None = None,
    recent_events: list[str] | None = None,
) -> str:
    parts = [
        "You are a data quality expert analyzing anomalies in a data pipeline.",
        "",
        "## Anomaly Details",
        _strip_pii(str(anomaly_details)),
    ]
    if lineage_context:
        parts.extend(["", "## Data Lineage Context", _strip_pii(lineage_context)])
    if schema_diffs:
        parts.extend(["", "## Recent Schema Changes", _strip_pii(str(schema_diffs))])
    if recent_events:
        parts.extend(
            [
                "",
                "## Recent Events",
                _strip_pii("\n".join(f"- {e}" for e in recent_events)),
            ]
        )
    parts.extend(
        [
            "",
            "## Task",
            "1. Explain the most likely root cause in plain English.",
            "2. List ranked hypotheses with confidence (high/medium/low) and evidence.",
            "3. Suggest specific investigation steps.",
            "",
            "Format your response as:",
            "SUMMARY: <one paragraph>",
            "HYPOTHESES:",
            "- [HIGH] <description> | Evidence: <evidence>",
            "- [MEDIUM] <description> | Evidence: <evidence>",
            "ACTIONS:",
            "- <action 1>",
            "- <action 2>",
        ]
    )
    return "\n".join(parts)


def _parse_response(text: str) -> Explanation:
    summary = ""
    hypotheses: list[Hypothesis] = []
    actions: list[str] = []

    section = None
    for line in text.split("\n"):
        line = line.strip()
        if line.startswith("SUMMARY:"):
            summary = line[len("SUMMARY:") :].strip()
            section = "summary"
        elif line == "HYPOTHESES:":
            section = "hypotheses"
        elif line == "ACTIONS:":
            section = "actions"
        elif section == "summary" and line and not summary:
            summary = line
        elif section == "hypotheses" and line.startswith("- "):
            conf_match = re.match(r"- \[(HIGH|MEDIUM|LOW)\]\s*(.*?)(?:\|\s*Evidence:\s*(.*))?$", line)
            if conf_match:
                conf_str = conf_match.group(1)
                conf_map = {"HIGH": 0.9, "MEDIUM": 0.6, "LOW": 0.3}
                hypotheses.append(
                    Hypothesis(
                        description=conf_match.group(2).strip(),
                        confidence=conf_map.get(conf_str, 0.5),
                        evidence=[conf_match.group(3).strip()] if conf_match.group(3) else [],
                    )
                )
            else:
                hypotheses.append(
                    Hypothesis(
                        description=line[2:].strip(),
                        confidence=0.5,
                        evidence=[],
                    )
                )
        elif section == "actions" and line.startswith("- "):
            actions.append(line[2:].strip())

    if not summary:
        summary = text[:500]

    return Explanation(
        summary=summary,
        hypotheses=hypotheses,
        suggested_actions=actions,
        tokens_used=0,
    )


async def explain_anomaly(
    anomaly_details: dict[str, Any],
    lineage_context: str | None = None,
    schema_diffs: list[dict] | None = None,
    recent_events: list[str] | None = None,
    provider: LLMProvider = LLMProvider.OPENAI,
    model: str | None = None,
    max_tokens: int = 1024,
) -> Explanation:
    """Generate LLM-based root-cause explanation for detected anomalies.

    The prompt is sanitized to strip PII before sending to any LLM provider.
    """
    prompt = _build_prompt(anomaly_details, lineage_context, schema_diffs, recent_events)

    if provider == LLMProvider.OPENAI:
        return await _call_openai(prompt, model or "gpt-4o-mini", max_tokens)
    elif provider == LLMProvider.ANTHROPIC:
        return await _call_anthropic(prompt, model or "claude-sonnet-4-20250514", max_tokens)
    elif provider == LLMProvider.OLLAMA:
        return await _call_ollama(prompt, model or "llama3.1", max_tokens)
    else:
        raise ValueError(f"Unsupported LLM provider: {provider}")


async def _call_openai(prompt: str, model: str, max_tokens: int) -> Explanation:
    try:
        import openai

        client = openai.AsyncOpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
        response = await client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=max_tokens,
            temperature=0.3,
        )
        text = response.choices[0].message.content or ""
        result = _parse_response(text)
        result.tokens_used = response.usage.total_tokens if response.usage else 0
        return result
    except ImportError:
        logger.error("openai package not installed")
        raise
    except Exception as e:
        logger.error("OpenAI API call failed: %s", e)
        raise


async def _call_anthropic(prompt: str, model: str, max_tokens: int) -> Explanation:
    try:
        import anthropic

        client = anthropic.AsyncAnthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))
        response = await client.messages.create(
            model=model,
            max_tokens=max_tokens,
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(block.text for block in response.content if block.type == "text")
        result = _parse_response(text)
        result.tokens_used = response.usage.input_tokens + response.usage.output_tokens
        return result
    except ImportError:
        logger.error("anthropic package not installed")
        raise
    except Exception as e:
        logger.error("Anthropic API call failed: %s", e)
        raise


async def _call_ollama(prompt: str, model: str, max_tokens: int) -> Explanation:
    try:
        import httpx

        async with httpx.AsyncClient(timeout=120) as client:
            resp = await client.post(
                os.environ.get("OLLAMA_URL", "http://localhost:11434") + "/api/generate",
                json={
                    "model": model,
                    "prompt": prompt,
                    "stream": False,
                    "options": {"num_predict": max_tokens},
                },
            )
            resp.raise_for_status()
            data = resp.json()
            text = data.get("response", "")
            result = _parse_response(text)
            result.tokens_used = data.get("eval_count", 0)
            return result
    except ImportError:
        logger.error("httpx package not installed")
        raise
    except Exception as e:
        logger.error("Ollama API call failed: %s", e)
        raise
