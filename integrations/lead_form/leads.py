"""Business logic: turn a form request into a lead in Odoo's CRM."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from html import escape

from odoo_client import OdooClient
from validation import LeadRequest

TAG_NAME = "Leasing"
SOURCE_NAME = "Formulario web leasing"
DUPLICATE_WINDOW_DAYS = 7


@dataclass
class LeadResult:
    lead_id: int
    created: bool  # False = the request was added to an existing open lead


class LeadService:
    def __init__(self, client: OdooClient, team_name: str = "Sales"):
        self.client = client
        self.team_name = team_name
        self._ids: dict[str, int | bool] = {}

    # --- Lookups (cached: they don't change between requests) ----------------
    def _lookup(self, model: str, name: str) -> int | bool:
        key = f"{model}:{name}"
        if key not in self._ids:
            found = self.client.execute(model, "search", [("name", "=", name)], limit=1)
            self._ids[key] = found[0] if found else False
        return self._ids[key]

    # --- Main flow ---------------------------------------------------------------
    def submit(self, req: LeadRequest) -> LeadResult:
        duplicate = self._find_recent_open_lead(req.email)
        if duplicate:
            self.client.execute(
                "crm.lead", "message_post", [duplicate],
                body=self._description(req, heading="Nueva solicitud del mismo cliente desde el formulario web"),
                message_type="comment", subtype_xmlid="mail.mt_note",
            )
            return LeadResult(duplicate, created=False)

        lead_id = self.client.execute("crm.lead", "create", [self._lead_vals(req)])[0]
        return LeadResult(lead_id, created=True)

    def _find_recent_open_lead(self, email: str) -> int | None:
        since = (datetime.now(timezone.utc) - timedelta(days=DUPLICATE_WINDOW_DAYS)).strftime("%Y-%m-%d %H:%M:%S")
        found = self.client.execute("crm.lead", "search", [
            ("email_from", "=ilike", email),
            ("create_date", ">=", since),
            ("won_status", "=", "pending"),   # neither won nor lost
        ], limit=1, order="create_date desc")
        return found[0] if found else None

    def _existing_partner(self, email: str) -> int | bool:
        found = self.client.execute("res.partner", "search", [("email", "=ilike", email)], limit=1)
        return found[0] if found else False

    def _lead_vals(self, req: LeadRequest) -> dict:
        vals = {
            "name": f"Leasing {req.vehicle_label} x{req.quantity} - {req.company or req.name}",
            "type": "lead",
            "contact_name": req.name,
            "partner_name": req.company,
            "email_from": req.email,
            "phone": req.phone,
            "description": self._description(req),
            "user_id": False,             # unassigned: the sales team decides who handles it
        }
        if req.budget:
            vals["expected_revenue"] = float(req.budget * req.quantity)
        if partner_id := self._existing_partner(req.email):
            vals["partner_id"] = partner_id
        if team_id := self._lookup("crm.team", self.team_name):
            vals["team_id"] = team_id
        if tag_id := self._lookup("crm.tag", TAG_NAME):
            vals["tag_ids"] = [(6, 0, [tag_id])]
        if source_id := self._lookup("utm.source", SOURCE_NAME):
            vals["source_id"] = source_id
        return vals

    @staticmethod
    def _description(req: LeadRequest, heading: str = "Solicitud de cotización de leasing") -> str:
        budget = f"US$ {req.budget:,.2f} por vehículo" if req.budget else "no indicado"
        rows = [
            ("Tipo de vehículo", req.vehicle_label),
            ("Cantidad", str(req.quantity)),
            ("Plazo deseado", f"{req.term_months} meses"),
            ("Presupuesto", budget),
            ("Teléfono", req.phone),
        ]
        items = "".join(f"<li><b>{escape(k)}:</b> {escape(v)}</li>" for k, v in rows)
        message = f"<p>{escape(req.message)}</p>" if req.message else ""
        return f"<p><b>{escape(heading)}</b></p><ul>{items}</ul>{message}"
