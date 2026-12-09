from decimal import Decimal

import pytest

from validation import is_spam, validate


def test_valid_form_is_normalized(valid_form):
    req, errors = validate(valid_form)
    assert errors == {}
    assert req.email == "ana@ejemplo.com"          # lowercased
    assert req.quantity == 3
    assert req.term_months == 48
    assert req.budget == Decimal("35000")          # "35,000" -> 35000
    assert req.vehicle_label == "Pickup"


@pytest.mark.parametrize("field, value", [
    ("nombre", "A"),
    ("email", "no-es-correo"),
    ("telefono", "123"),
    ("tipo_vehiculo", "avion"),
    ("cantidad", "0"),
    ("cantidad", "abc"),
    ("plazo", "18"),
    ("monto", "-5"),
    ("monto", "mucho"),
])
def test_invalid_field(valid_form, field, value):
    valid_form[field] = value
    req, errors = validate(valid_form)
    assert req is None
    assert field in errors


def test_consent_is_required(valid_form):
    del valid_form["acepta"]
    _, errors = validate(valid_form)
    assert "acepta" in errors


def test_optional_fields_can_be_empty(valid_form):
    valid_form.update(empresa="", monto="", mensaje="")
    req, errors = validate(valid_form)
    assert errors == {}
    assert req.budget is None


def test_honeypot():
    assert is_spam({"sitio_web": "http://spam.example"})
    assert not is_spam({"sitio_web": ""})
    assert not is_spam({})


def test_brand_and_branch_are_optional_but_checked(valid_form):
    req, errors = validate(valid_form)
    assert not errors and req.brand == "" and req.branch == ""
    valid_form.update(marca="Ferrari", sucursal="Liberia")
    _, errors = validate(valid_form)
    assert set(errors) == {"marca", "sucursal"}


def test_utm_odd_values_are_dropped(valid_form):
    valid_form.update(utm_source="facebook", utm_medium="<script>", utm_campaign="x" * 101)
    req, errors = validate(valid_form)
    assert not errors
    assert req.utm == {"utm_source": "facebook"}
