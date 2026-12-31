import uuid

from sqlalchemy import select

from app.models.alert import AlertChannel, AlertDelivery
from app.services.alert_dispatcher import dispatch_alert, flush_digests, route_for, send_test_notification
from app.services.alert_service import build_alert_email_html, send_email_alert

ORG = uuid.UUID("00000000-0000-0000-0000-000000000001")


def test_severity_routing():
    assert [route_for(s) for s in ("critical", "high", "medium", "low", "info")] == [
        "critical",
        "warning",
        "warning",
        "info",
        "info",
    ]


async def test_email_is_built_and_sent(mock_smtp):
    assert await send_email_alert(["a@example.com"], "Subject", "<b>body</b>")
    assert mock_smtp[0]["To"] == "a@example.com"


async def test_delivery_dedup_digest_and_tracking(db, mock_smtp, mock_redis):
    db.add(
        AlertChannel(
            org_id=ORG, name="mail", channel_type="email", enabled=True, configuration={"recipients": ["a@example.com"]}
        )
    )
    await db.commit()
    anomaly_id = None

    first = await dispatch_alert(db, "high", "<script>", anomaly_id, "orders")
    assert first[0]["status"] == "sent"
    assert "<script>" not in str(mock_smtp[0].get_payload()[0])

    low = await dispatch_alert(db, "low", "small thing")
    assert low[0]["status"] == "digested"
    assert await flush_digests(db) == 1
    assert await flush_digests(db) == 0
    await db.commit()
    statuses = [d.status for d in (await db.execute(select(AlertDelivery))).scalars()]
    assert sorted(statuses) == ["digested", "sent", "sent"]

    channel = (await db.execute(select(AlertChannel))).scalar_one()
    assert await send_test_notification(db, str(channel.id))


def test_email_template_escapes_input():
    breach = dict.fromkeys(
        ["metric_name", "actual_value", "threshold_operator", "threshold_value", "breached_at"], "<x>"
    )
    assert "<x>" not in build_alert_email_html("<x>", [breach])
