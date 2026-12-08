import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


VALID_FORM = {
    "nombre": "Ana Pérez",
    "email": "Ana@Ejemplo.com",
    "telefono": "+506 8888-1234",
    "empresa": "Transportes del Valle",
    "tipo_vehiculo": "pickup",
    "cantidad": "3",
    "plazo": "48",
    "monto": "35,000",
    "mensaje": "Necesitamos tres pickups para el equipo de campo.",
    "acepta": "on",
}


@pytest.fixture
def valid_form():
    return dict(VALID_FORM)


class FakeClient:
    """Stands in for OdooClient: records calls and returns canned answers."""

    def __init__(self, existing_lead=None, existing_partner=None):
        self.calls = []
        self.existing_lead = existing_lead
        self.existing_partner = existing_partner

    def execute(self, model, method, *args, **kwargs):
        self.calls.append((model, method, args, kwargs))
        if method == "search":
            if model == "crm.lead":
                return [self.existing_lead] if self.existing_lead else []
            if model == "res.partner":
                return [self.existing_partner] if self.existing_partner else []
            return [{"crm.team": 1, "crm.tag": 9, "utm.source": 12}[model]]
        if method == "create":
            return [101]
        if method == "message_post":
            return 555
        raise AssertionError(f"unexpected call {model}.{method}")

    def called(self, model, method):
        return [c for c in self.calls if c[0] == model and c[1] == method]
