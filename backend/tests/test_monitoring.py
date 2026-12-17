import apps.monitoring as monitoring
from apps.db.redis import RedisError


async def test_health(anonymous, clean, monkeypatch):
    response = await anonymous.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

    async def down():
        raise RedisError

    monkeypatch.setattr(monitoring, "ping", down)
    response = await anonymous.get("/health")
    assert response.status_code == 503
    assert response.json()["code"] == "session_store_down"


def test_errors_are_sent_without_personal_data(monkeypatch):
    sent = {}
    monkeypatch.setattr(monitoring.settings, "SENTRY_DSN", "https://key@example.org/1")
    monkeypatch.setattr(monitoring.sentry_sdk, "init", sent.update)
    monitoring.start_monitoring()
    assert sent["send_default_pii"] is False
    assert sent["include_local_variables"] is False
    assert sent["max_request_body_size"] == "never"

    event = {"request": {"url": "/api/v1/students", "query_string": "q=Malika"}}
    assert sent["before_send"](event, {}) == {"request": {"url": "/api/v1/students"}}
