import pytest

from app.ml import explainer

SECRETS = ["jane@example.com", "123-45-6789", "4111 1111 1111 1111"]


@pytest.mark.parametrize("secret", SECRETS)
def test_personal_data_is_stripped(secret):
    assert secret not in explainer._strip_pii(f"value was {secret} today")


async def test_prompt_holds_no_raw_values_and_response_is_parsed(mock_llm_client):
    explanation = await explainer.explain_anomaly(
        {"metric": "null_rate", "note": "jane@example.com 123-45-6789"},
        lineage_context="orders <- raw",
        schema_diffs=[{"column": "a"}],
        recent_events=["deploy"],
    )
    assert "jane@example.com" not in mock_llm_client[0] and "123-45-6789" not in mock_llm_client[0]
    assert explanation.hypotheses[0].confidence == 0.9
    assert explanation.suggested_actions == ["check the job"]
