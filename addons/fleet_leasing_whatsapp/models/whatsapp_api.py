"""WhatsApp Business Cloud API client (Meta Graph API).

Configuration in system parameters (Settings > Technical > System Parameters):
    fleet_leasing_whatsapp.api_url          default: the local simulator; in production https://graph.facebook.com/v23.0
    fleet_leasing_whatsapp.phone_number_id  ID of the business number in Meta
    fleet_leasing_whatsapp.access_token     Meta system user token
    fleet_leasing_whatsapp.default_country  code added to local numbers (506 = Costa Rica)
"""

import logging
import re

import requests

from odoo import api, models

_logger = logging.getLogger(__name__)

TIMEOUT = 10  # seconds: the daily job shouldn't hang if Meta doesn't respond


class WhatsAppError(Exception):
    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code


class FleetLeasingWhatsAppApi(models.AbstractModel):
    _name = "fleet.leasing.whatsapp.api"
    _description = "Cliente de WhatsApp Business Cloud API"

    @api.model
    def _config(self):
        params = self.env["ir.config_parameter"].sudo()
        get = lambda key, default=None: params.get_param(f"fleet_leasing_whatsapp.{key}", default)
        return {
            "api_url": (get("api_url") or "").rstrip("/"),
            "phone_number_id": get("phone_number_id"),
            "access_token": get("access_token"),
            "default_country": get("default_country", "506"),
            "lang": get("template_lang", "es"),
        }

    @api.model
    def _normalize_phone(self, phone, default_country="506"):
        """Return the number in the format Meta expects (country code and number, digits only) or False.

        "8888-1234" -> "50688881234" ; "+506 8888 1234" -> "50688881234" ; "00 1 305..." -> "1305..."
        """
        if not phone:
            return False
        digits = re.sub(r"\D", "", phone)
        if phone.strip().startswith("00"):
            digits = digits[2:]
        elif not phone.strip().startswith("+") and len(digits) == 8:
            digits = f"{default_country}{digits}"   # local Costa Rica number
        return digits if 10 <= len(digits) <= 15 else False

    @api.model
    def _send_template(self, to, template_name, params):
        """Send an approved template. Returns the `wamid` or raises WhatsAppError."""
        config = self._config()
        if not (config["api_url"] and config["phone_number_id"] and config["access_token"]):
            raise WhatsAppError("WhatsApp no está configurado (URL, phone_number_id o token).")

        payload = {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "template",
            "template": {
                "name": template_name,
                "language": {"code": config["lang"]},
                "components": [{
                    "type": "body",
                    "parameters": [{"type": "text", "text": str(value)} for value in params],
                }],
            },
        }
        url = f"{config['api_url']}/{config['phone_number_id']}/messages"
        try:
            response = requests.post(
                url, json=payload, timeout=TIMEOUT,
                headers={"Authorization": f"Bearer {config['access_token']}"},
            )
        except requests.RequestException as exc:
            raise WhatsAppError(f"No se pudo conectar con WhatsApp: {exc}") from exc

        try:
            data = response.json()
        except ValueError:
            data = {}
        if response.status_code >= 400 or "error" in data:
            error = data.get("error", {})
            raise WhatsAppError(
                f"WhatsApp rechazó el mensaje ({response.status_code}): {error.get('message', response.text[:200])}",
                code=error.get("code"),
            )
        try:
            return data["messages"][0]["id"]
        except (KeyError, IndexError, TypeError) as exc:
            raise WhatsAppError(f"Respuesta inesperada de WhatsApp: {data}") from exc
