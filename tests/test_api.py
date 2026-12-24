from subprocess import CompletedProcess

from fastapi.testclient import TestClient
from app import main


def new_client():
    return TestClient(main.app)


def test_health_is_public():
    assert new_client().get("/health").json()["status"] == "ok"


def test_dashboard_is_served():
    assert "ASTRA VirtualPhone" in new_client().get("/").text


def test_session_cookie_is_created():
    response = new_client().post("/session")
    assert response.status_code == 200
    assert response.cookies.get("astra_session")
    assert "httponly" in response.headers.get("set-cookie", "").lower()


def test_protected_route_rejects_missing_session():
    assert new_client().get("/devices").status_code == 401


def test_devices_accepts_session_cookie(monkeypatch):
    monkeypatch.setattr(main, "adb", lambda *a, **k: CompletedProcess(a, 0, b"List of devices attached\nemulator-5554 device product:sdk\n", b""))
    client = new_client()
    session = client.post("/session")
    response = client.get("/devices", cookies=session.cookies)
    assert response.status_code == 200
    assert "emulator-5554 device" in response.json()["devices"][0]


def test_devices_accepts_api_header(monkeypatch):
    monkeypatch.setattr(main, "API_TOKEN", "test-secret")
    monkeypatch.setattr(main, "adb", lambda *a, **k: CompletedProcess(a, 0, b"List of devices attached\n", b""))
    response = new_client().get("/devices", headers={"X-API-Token": "test-secret"})
    assert response.status_code == 200


def test_tap_uses_validated_coordinates(monkeypatch):
    calls = []
    monkeypatch.setattr(main, "connected_devices", lambda: ["emulator-5554"])
    monkeypatch.setattr(main, "adb", lambda *a, **k: calls.append(a) or CompletedProcess(a, 0, b"", b""))
    client = new_client()
    session = client.post("/session")
    response = client.post("/control/tap", json={"x": 123, "y": 456}, cookies=session.cookies)
    assert response.status_code == 200
    assert calls[0][-3:] == ("tap", "123", "456")


def test_tap_rejects_out_of_range_coordinates():
    client = new_client()
    session = client.post("/session")
    response = client.post("/control/tap", json={"x": -1, "y": 456}, cookies=session.cookies)
    assert response.status_code == 422


def test_key_is_allowlisted():
    client = new_client()
    session = client.post("/session")
    response = client.post("/control/key", json={"key": "UNKNOWN"}, cookies=session.cookies)
    assert response.status_code == 422


def test_text_rejects_shell_metacharacters():
    client = new_client()
    session = client.post("/session")
    response = client.post("/control/text", json={"text": "hello;reboot"}, cookies=session.cookies)
    assert response.status_code == 422
