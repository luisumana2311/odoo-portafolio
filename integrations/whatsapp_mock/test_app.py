import pytest

import app as mock


@pytest.fixture
def client():
    mock.messages.clear()
    return mock.app.test_client()


def _payload(to="50688887777", name="recordatorio_pago_leasing", params=("Ana", "4", "LEA/2026/0001", "$ 657.04", "03/12/2026")):
    return {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "template",
        "template": {
            "name": name,
            "language": {"code": "es"},
            "components": [{"type": "body", "parameters": [{"type": "text", "text": p} for p in params]}],
        },
    }


AUTH = {"Authorization": "Bearer mock-token"}


def test_valid_template_returns_wamid(client):
    resp = client.post("/v23.0/123/messages", json=_payload(), headers=AUTH)
    assert resp.status_code == 200
    assert resp.get_json()["messages"][0]["id"].startswith("wamid.")
    assert "cuota 4 de su contrato de leasing LEA/2026/0001" in mock.messages[0]["text"]


def test_bad_token(client):
    resp = client.post("/v23.0/123/messages", json=_payload(), headers={"Authorization": "Bearer x"})
    assert resp.status_code == 401
    assert resp.get_json()["error"]["code"] == 190


@pytest.mark.parametrize("payload, code", [
    (_payload(to="123"), 100),
    (_payload(to="50688880000"), 131026),
    (_payload(name="no_existe"), 132001),
    (_payload(params=("solo uno",)), 132000),
    ({**_payload(), "type": "text"}, 131047),
])
def test_errors_use_meta_codes(client, payload, code):
    resp = client.post("/v23.0/123/messages", json=payload, headers=AUTH)
    assert resp.status_code >= 400
    assert resp.get_json()["error"]["code"] == code
    assert not mock.messages
