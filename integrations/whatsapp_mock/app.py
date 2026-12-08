"""Local simulator of the WhatsApp Business Cloud API (Meta Graph API).

Accepts the same request as the real endpoint
    POST /{version}/{phone_number_id}/messages
and answers the same way: a message id (`wamid`) when all is well, or an error in Meta's format.
It keeps what it receives in memory and shows it at http://localhost:8001 as a chat.

It's for developing and testing without a Meta account or sending real messages. Moving to
production only means pointing the URL at https://graph.facebook.com and using a real token.
"""

import os
import re
import uuid
from datetime import datetime

from flask import Flask, jsonify, render_template, request

TOKEN = os.environ.get("WHATSAPP_MOCK_TOKEN", "mock-token")

# Templates the "Meta account" has approved. {{n}} are replaced by the body parameters.
APPROVED_TEMPLATES = {
    ("recordatorio_pago_leasing", "es"): (
        "Hola {{1}}, le recordamos que la cuota {{2}} de su contrato de leasing {{3}} "
        "por {{4}} vence el {{5}}. Si ya pagó, ignore este mensaje."
    ),
    ("cuota_vencida_leasing", "es"): (
        "Hola {{1}}, la cuota {{2}} de su contrato de leasing {{3}} por {{4}} venció el {{5}} "
        "y está pendiente de pago. Si ya pagó, por favor envíenos el comprobante."
    ),
}

app = Flask(__name__)
messages: list[dict] = []


def meta_error(status: int, code: int, message: str, error_type: str = "OAuthException"):
    """Same error shape as the Graph API."""
    return jsonify({"error": {"message": message, "type": error_type, "code": code,
                              "fbtrace_id": uuid.uuid4().hex[:12]}}), status


@app.post("/<version>/<phone_number_id>/messages")
def send_message(version, phone_number_id):
    if request.headers.get("Authorization") != f"Bearer {TOKEN}":
        return meta_error(401, 190, "Invalid OAuth access token.")

    body = request.get_json(silent=True) or {}
    if body.get("messaging_product") != "whatsapp":
        return meta_error(400, 100, "The parameter messaging_product is required.", "GraphMethodException")
    to = str(body.get("to", ""))
    if not re.fullmatch(r"\d{8,15}", to):
        return meta_error(400, 100, "Invalid parameter: to", "GraphMethodException")
    if to.endswith("0000"):
        # Simulates a number that isn't on WhatsApp, to test the error path.
        return meta_error(400, 131026, "Message undeliverable.", "GraphMethodException")
    if body.get("type") != "template":
        # Outside the 24-hour window Meta only allows templates.
        return meta_error(400, 131047, "Re-engagement message: use an approved template.", "GraphMethodException")

    template = body.get("template", {})
    key = (template.get("name"), template.get("language", {}).get("code"))
    if key not in APPROVED_TEMPLATES:
        return meta_error(404, 132001, f"Template name does not exist in the translation: {key}",
                          "GraphMethodException")

    params = [p.get("text", "") for c in template.get("components", []) if c.get("type") == "body"
              for p in c.get("parameters", [])]
    text = APPROVED_TEMPLATES[key]
    expected = len(re.findall(r"\{\{\d+\}\}", text))
    if len(params) != expected:
        return meta_error(400, 132000, f"Number of parameters does not match: expected {expected}, got {len(params)}",
                          "GraphMethodException")
    for i, value in enumerate(params, start=1):
        text = text.replace(f"{{{{{i}}}}}", value)

    wamid = f"wamid.MOCK{uuid.uuid4().hex.upper()}"
    messages.append({
        "id": wamid, "to": to, "template": key[0], "text": text,
        "phone_number_id": phone_number_id, "received": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    return jsonify({"messaging_product": "whatsapp", "contacts": [{"input": to, "wa_id": to}],
                    "messages": [{"id": wamid}]})


@app.get("/")
def inbox():
    return render_template("inbox.html", messages=list(reversed(messages)))


@app.get("/api/messages")
def list_messages():
    return jsonify(messages)


@app.delete("/api/messages")
def clear_messages():
    messages.clear()
    return "", 204
