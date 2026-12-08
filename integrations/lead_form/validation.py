"""Validation of the quote form. Has no Flask or Odoo dependencies: easy to test."""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

VEHICLE_TYPES = {
    "sedan": "Sedán",
    "suv": "SUV",
    "pickup": "Pickup",
    "camion": "Camión liviano",
    "flotilla": "Flotilla (varios tipos)",
}
TERMS = (12, 24, 36, 48, 60)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^\+?[\d\s\-()]{8,20}$")


@dataclass
class LeadRequest:
    name: str
    email: str
    phone: str
    company: str
    vehicle_type: str
    quantity: int
    term_months: int
    budget: Decimal | None
    message: str

    @property
    def vehicle_label(self) -> str:
        return VEHICLE_TYPES[self.vehicle_type]


def validate(form) -> tuple[LeadRequest | None, dict[str, str]]:
    """Return (request, {}) if the form is valid, or (None, {field: error})."""
    get = lambda key: (form.get(key) or "").strip()
    errors: dict[str, str] = {}

    name = get("nombre")
    if len(name) < 3:
        errors["nombre"] = "Escribe tu nombre completo."
    elif len(name) > 100:
        errors["nombre"] = "El nombre es demasiado largo."

    email = get("email").lower()
    if not EMAIL_RE.match(email):
        errors["email"] = "Escribe un correo válido."

    phone = get("telefono")
    if not PHONE_RE.match(phone):
        errors["telefono"] = "Escribe un teléfono válido (al menos 8 dígitos)."

    company = get("empresa")[:100]

    vehicle_type = get("tipo_vehiculo")
    if vehicle_type not in VEHICLE_TYPES:
        errors["tipo_vehiculo"] = "Elige un tipo de vehículo."

    quantity = 0
    try:
        quantity = int(get("cantidad") or "1")
        if not 1 <= quantity <= 500:
            raise ValueError
    except ValueError:
        errors["cantidad"] = "La cantidad debe estar entre 1 y 500."

    term = 0
    try:
        term = int(get("plazo"))
        if term not in TERMS:
            raise ValueError
    except ValueError:
        errors["plazo"] = "Elige un plazo."

    budget = None
    raw_budget = get("monto").replace(",", "").replace("$", "")
    if raw_budget:
        try:
            budget = Decimal(raw_budget)
            if budget <= 0 or budget > Decimal("10000000"):
                raise InvalidOperation
        except InvalidOperation:
            errors["monto"] = "Escribe un monto válido en dólares, o déjalo vacío."

    message = get("mensaje")[:2000]

    if form.get("acepta") != "on":
        errors["acepta"] = "Necesitamos tu autorización para contactarte."

    if errors:
        return None, errors
    return LeadRequest(name, email, phone, company, vehicle_type, quantity, term, budget, message), {}


def is_spam(form) -> bool:
    """Honeypot: field hidden with CSS that people don't see or fill in, but bots do."""
    return bool((form.get("sitio_web") or "").strip())
