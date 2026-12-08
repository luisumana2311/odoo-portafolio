"""End-to-end test against the real Odoo (the docker-compose one).

Doesn't run by default. To run it:
    docker compose run --rm -e ODOO_INTEGRATION=1 lead-form sh -c "pip install -q -r requirements-dev.txt && pytest"
"""

import os
import uuid

import pytest

from leads import LeadService
from odoo_client import OdooClient
from validation import validate

pytestmark = pytest.mark.skipif(os.environ.get("ODOO_INTEGRATION") != "1", reason="needs Odoo running")


@pytest.fixture
def odoo():
    return OdooClient(
        url=os.environ.get("ODOO_URL", "http://localhost:8069"),
        db=os.environ.get("ODOO_DB", "demo"),
        login=os.environ["ODOO_API_LOGIN"],
        api_key=os.environ["ODOO_API_KEY"],
    )


def test_lead_round_trip(odoo, valid_form):
    valid_form["email"] = f"prueba-{uuid.uuid4().hex[:8]}@example.com"
    req, _ = validate(valid_form)
    service = LeadService(odoo)

    first = service.submit(req)
    try:
        assert first.created
        lead = odoo.execute("crm.lead", "read", [first.lead_id],
                            fields=["email_from", "type", "tag_ids", "source_id", "team_id", "user_id", "expected_revenue"])[0]
        assert lead["email_from"] == req.email
        assert lead["type"] == "lead"
        assert lead["tag_ids"] and lead["source_id"] and lead["team_id"]
        assert lead["user_id"] is False
        assert lead["expected_revenue"] == 105000.0

        # The same person writes again: no second lead is created.
        second = service.submit(req)
        assert second.lead_id == first.lead_id and not second.created
    finally:
        odoo.execute("crm.lead", "write", [first.lead_id], {"active": False})  # archive the test lead
