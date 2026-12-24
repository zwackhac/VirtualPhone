from fastapi.testclient import TestClient
from subprocess import CompletedProcess
from app import main

client = TestClient(main.app)

def auth(monkeypatch):
    monkeypatch.setattr(main, "API_TOKEN", "test-secret")

def test_health_is_public():
    assert client.get("/health").json()["status"] == "ok"

def test_protected_route_rejects_missing_token(monkeypatch):
    auth(monkeypatch)
    assert client.get("/devices").status_code == 401

def test_devices_requires_auth_and_returns_adb_output(monkeypatch):
    auth(monkeypatch)
    monkeypatch.setattr(main, "adb", lambda *a, **k: CompletedProcess(a, 0, b"List of devices attached\nemulator-5554 device product:sdk\n", b""))
    response = client.get("/devices", headers={"X-API-Token": "test-secret"})
    assert response.status_code == 200
    assert "emulator-5554 device" in response.json()["devices"][0]

def test_tap_uses_validated_coordinates(monkeypatch):
    auth(monkeypatch)
    calls = []
    monkeypatch.setattr(main, "connected_devices", lambda: ["emulator-5554"])
    monkeypatch.setattr(main, "adb", lambda *a, **k: calls.append(a) or CompletedProcess(a, 0, b"", b""))
    response = client.post("/control/tap", json={"x": 123, "y": 456}, headers={"X-API-Token": "test-secret"})
    assert response.status_code == 200
    assert calls[0][-3:] == ("tap", "123", "456")

def test_tap_rejects_out_of_range_coordinates(monkeypatch):
    auth(monkeypatch)
    assert client.post("/control/tap", json={"x": -1, "y": 456}, headers={"X-API-Token": "test-secret"}).status_code == 422

def test_key_is_allowlisted(monkeypatch):
    auth(monkeypatch)
    assert client.post("/control/key", json={"key": "UNKNOWN"}, headers={"X-API-Token": "test-secret"}).status_code == 422

def test_dashboard_is_served():
    assert "ASTRA VirtualPhone" in client.get("/").text


def test_text_rejects_shell_metacharacters(monkeypatch):
    auth(monkeypatch)
    response = client.post("/control/text", json={"text": "hello;reboot"}, headers={"X-API-Token": "test-secret"})
    assert response.status_code == 422
