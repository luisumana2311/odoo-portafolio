"""Leasing quote form that creates leads in Odoo over XML-RPC.

Run:  flask --app app run   (or with gunicorn in Docker, see the Dockerfile)
"""

import logging
import os

from flask import Flask, redirect, render_template, request, url_for

from leads import LeadService
from odoo_client import OdooClient, OdooError
from validation import BRANCHES, BRANDS, TERMS, UTM_FIELDS, VEHICLE_TYPES, clean_utm, is_spam, validate

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
_logger = logging.getLogger("lead_form")


def create_app(service: LeadService | None = None) -> Flask:
    app = Flask(__name__)

    if service is None:
        client = OdooClient(
            url=os.environ.get("ODOO_URL", "http://localhost:8069"),
            db=os.environ.get("ODOO_DB", "demo"),
            login=os.environ["ODOO_API_LOGIN"],
            api_key=os.environ["ODOO_API_KEY"],
        )
        service = LeadService(client, team_name=os.environ.get("ODOO_LEAD_TEAM", "Sales"))

    def render_form(values=None, errors=None, status=200, general_error=None):
        return render_template(
            "form.html",
            values=values or {"cantidad": "1", "plazo": "36", **clean_utm(request.args)},
            errors=errors or {},
            general_error=general_error,
            vehicle_types=VEHICLE_TYPES,
            terms=TERMS,
            brands=BRANDS,
            branches=BRANCHES,
            utm_fields=UTM_FIELDS,
        ), status

    @app.get("/")
    def form():
        return render_form()

    @app.post("/")
    def submit():
        if is_spam(request.form):
            _logger.warning("Submission discarded by honeypot (ip=%s)", request.remote_addr)
            return redirect(url_for("thanks"))  # the bot thinks it worked

        lead_request, errors = validate(request.form)
        if errors:
            return render_form(request.form, errors, status=400)

        try:
            result = service.submit(lead_request)
        except OdooError:
            _logger.exception("Could not create the lead in Odoo")
            return render_form(
                request.form, status=503,
                general_error="No pudimos registrar tu solicitud en este momento. Inténtalo de nuevo en unos minutos.",
            )

        _logger.info("Lead %s %s for %s", result.lead_id, "created" if result.created else "updated", lead_request.email)
        # Post/Redirect/Get: reloading the thank-you page doesn't resubmit the form.
        return redirect(url_for("thanks"))

    @app.get("/gracias")
    def thanks():
        return render_template("gracias.html")

    @app.get("/health")
    def health():
        return {"status": "ok"}

    return app


if __name__ == "__main__":
    create_app().run(debug=True)
