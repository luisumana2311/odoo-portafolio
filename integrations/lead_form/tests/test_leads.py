from conftest import FakeClient

from leads import LeadService
from validation import validate


def _request(form):
    req, errors = validate(form)
    assert not errors
    return req


def test_creates_lead_with_crm_data(valid_form):
    client = FakeClient(existing_partner=77)
    result = LeadService(client).submit(_request(valid_form))

    assert result.lead_id == 101 and result.created
    (_, _, (vals_list,), _), = client.called("crm.lead", "create")
    vals = vals_list[0]
    assert vals["name"] == "Leasing Pickup x3 - Transportes del Valle"
    assert vals["type"] == "lead"
    assert vals["email_from"] == "ana@ejemplo.com"
    assert vals["partner_id"] == 77                      # linked to the existing customer
    assert vals["team_id"] == 1
    assert vals["tag_ids"] == [(6, 0, [9])]
    assert vals["source_id"] == 12
    assert vals["user_id"] is False                      # not assigned to the API user
    assert vals["expected_revenue"] == 105000.0          # 35 000 x 3
    assert "48 meses" in vals["description"]


def test_new_customer_without_partner(valid_form):
    client = FakeClient(existing_partner=None)
    LeadService(client).submit(_request(valid_form))
    vals = client.called("crm.lead", "create")[0][2][0][0]
    assert "partner_id" not in vals


def test_duplicate_goes_to_existing_lead(valid_form):
    client = FakeClient(existing_lead=42)
    result = LeadService(client).submit(_request(valid_form))

    assert result.lead_id == 42 and not result.created
    assert not client.called("crm.lead", "create")
    (_, _, (ids,), kwargs), = client.called("crm.lead", "message_post")
    assert ids == [42]
    assert kwargs["subtype_xmlid"] == "mail.mt_note"


def test_duplicate_search_uses_email_and_open_leads(valid_form):
    client = FakeClient()
    LeadService(client).submit(_request(valid_form))
    domain = client.called("crm.lead", "search")[0][2][0]
    assert ("email_from", "=ilike", "ana@ejemplo.com") in domain
    assert ("won_status", "=", "pending") in domain


def test_user_text_is_escaped(valid_form):
    valid_form["mensaje"] = "<script>alert('x')</script>"
    client = FakeClient()
    LeadService(client).submit(_request(valid_form))
    description = client.called("crm.lead", "create")[0][2][0][0]["description"]
    assert "<script>" not in description
    assert "&lt;script&gt;" in description


def test_lookups_are_cached(valid_form):
    client = FakeClient()
    service = LeadService(client)
    service.submit(_request(valid_form))
    service.submit(_request(valid_form))
    assert len(client.called("crm.tag", "search")) == 1


def test_brand_branch_and_campaign(valid_form):
    valid_form.update(marca="BMW", sucursal="Cartago",
                      utm_source="facebook", utm_medium="cpc", utm_campaign="leasing-dic")
    client = FakeClient()
    LeadService(client).submit(_request(valid_form))
    vals = client.called("crm.lead", "create")[0][2][0][0]
    assert vals["vehicle_brand_id"] == 62
    assert vals["team_id"] == 5                          # "Sucursal Cartago", not the default team
    assert (vals["source_id"], vals["medium_id"], vals["campaign_id"]) == (12, 13, 14)
    assert "BMW" in vals["description"] and "leasing-dic" in vals["description"]


def test_new_campaign_is_created(valid_form):
    valid_form.update(utm_source="tiktok", utm_campaign="nueva")
    client = FakeClient(unknown={"utm.source", "utm.campaign"})
    LeadService(client).submit(_request(valid_form))
    vals = client.called("crm.lead", "create")[0][2][0][0]
    assert vals["source_id"] == 201 and vals["campaign_id"] == 203
    assert [c[2][0] for c in client.called("utm.campaign", "create")] == [[{"name": "nueva"}]]


def test_no_brand_or_branch_keeps_defaults(valid_form):
    client = FakeClient()
    LeadService(client).submit(_request(valid_form))
    vals = client.called("crm.lead", "create")[0][2][0][0]
    assert "vehicle_brand_id" not in vals and vals["team_id"] == 1
    assert vals["source_id"] == 12 and "medium_id" not in vals
