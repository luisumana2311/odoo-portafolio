import pytest

from app import create_app
from leads import LeadResult
from odoo_client import OdooError


class FakeService:
    def __init__(self, fail=False):
        self.fail = fail
        self.received = []

    def submit(self, req):
        if self.fail:
            raise OdooError("Odoo is down")
        self.received.append(req)
        return LeadResult(101, created=True)


@pytest.fixture
def service():
    return FakeService()


@pytest.fixture
def client(service):
    app = create_app(service)
    app.testing = True
    return app.test_client()


def test_form_renders(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert "Cotiza el leasing" in resp.get_data(as_text=True)


def test_valid_submission_redirects_to_thanks(client, service, valid_form):
    resp = client.post("/", data=valid_form)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/gracias")
    assert service.received[0].email == "ana@ejemplo.com"


def test_invalid_submission_shows_errors_and_keeps_values(client, service, valid_form):
    valid_form["email"] = "malo"
    resp = client.post("/", data=valid_form)
    html = resp.get_data(as_text=True)
    assert resp.status_code == 400
    assert "Escribe un correo válido" in html
    assert "Transportes del Valle" in html           # what was typed isn't lost
    assert not service.received


def test_odoo_down_shows_friendly_error(valid_form):
    app = create_app(FakeService(fail=True))
    resp = app.test_client().post("/", data=valid_form)
    html = resp.get_data(as_text=True)
    assert resp.status_code == 503
    assert "No pudimos registrar tu solicitud" in html
    assert "Odoo is down" not in html                # internal details aren't shown


def test_honeypot_is_silently_discarded(client, service, valid_form):
    valid_form["sitio_web"] = "http://spam.example"
    resp = client.post("/", data=valid_form)
    assert resp.status_code == 302
    assert not service.received


def test_health(client):
    assert client.get("/health").get_json() == {"status": "ok"}


def test_campaign_link_is_kept_in_the_form(client, service, valid_form):
    page = client.get("/?utm_source=facebook&utm_campaign=leasing-dic&utm_medium=<b>").get_data(as_text=True)
    assert 'name="utm_source" value="facebook"' in page
    assert 'name="utm_campaign" value="leasing-dic"' in page
    assert 'name="utm_medium"' not in page               # "<b>" isn't a valid campaign value
    client.post("/", data={**valid_form, "utm_source": "facebook"})
    assert service.received[0].utm == {"utm_source": "facebook"}
