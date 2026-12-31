import json

from app.services import report_generator as rg

DATA = rg.build_report_data(
    asset_name="<orders>",
    trust_score={
        "overall_score": 91,
        "health_status": "healthy",
        "dimensions": [{"dimension": "validity", "score": 91, "weight": 1.0}],
    },
)


def test_html_is_escaped_and_json_is_valid():
    html = rg.generate_report_html(DATA)
    assert "&lt;orders&gt;" in html and "<orders>" not in html
    assert json.loads(rg.generate_report_json(DATA))["asset_name"] == "<orders>"
    assert rg.generate_report_pdf(DATA)


def test_fallback_template_is_escaped_too():
    assert "<orders>" not in rg._fallback_html_report(DATA)
