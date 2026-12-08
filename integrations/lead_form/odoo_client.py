"""Minimal XML-RPC client for Odoo's external API.

Authenticates with an API key (not the user's password) and exposes `execute`, a thin
wrapper over `execute_kw`. All of the integration's code goes through here, so moving to the
JSON-2 API (the replacement for XML-RPC from Odoo 19 on) would only mean changing this class.
"""

import logging
import xmlrpc.client

_logger = logging.getLogger(__name__)


class OdooError(Exception):
    """Odoo could not be reached or rejected the request."""


class OdooClient:
    def __init__(self, url: str, db: str, login: str, api_key: str, timeout: float = 15.0):
        self.url = url.rstrip("/")
        self.db = db
        self.login = login
        self._api_key = api_key
        self._timeout = timeout
        self._uid = None

    def _proxy(self, endpoint: str) -> xmlrpc.client.ServerProxy:
        transport = _TimeoutTransport(self._timeout) if self.url.startswith("http://") \
            else _TimeoutSafeTransport(self._timeout)
        return xmlrpc.client.ServerProxy(f"{self.url}/xmlrpc/2/{endpoint}", transport=transport, allow_none=True)

    @property
    def uid(self) -> int:
        if self._uid is None:
            try:
                uid = self._proxy("common").authenticate(self.db, self.login, self._api_key, {})
            except (OSError, xmlrpc.client.Error) as exc:
                raise OdooError(f"Could not connect to Odoo at {self.url}: {exc}") from exc
            if not uid:
                raise OdooError("Odoo rejected the credentials (check ODOO_API_LOGIN and ODOO_API_KEY)")
            self._uid = uid
        return self._uid

    def execute(self, model: str, method: str, *args, **kwargs):
        try:
            return self._proxy("object").execute_kw(
                self.db, self.uid, self._api_key, model, method, list(args), kwargs,
            )
        except xmlrpc.client.Fault as exc:
            # The Fault carries Odoo's full traceback: log it, but don't pass it to the user.
            _logger.error("Odoo returned an error on %s.%s: %s", model, method, exc.faultString)
            raise OdooError(f"Odoo returned an error on {model}.{method}") from exc
        except (OSError, xmlrpc.client.Error) as exc:
            raise OdooError(f"Could not connect to Odoo at {self.url}: {exc}") from exc


class _TimeoutTransport(xmlrpc.client.Transport):
    def __init__(self, timeout: float):
        super().__init__()
        self._timeout = timeout

    def make_connection(self, host):
        conn = super().make_connection(host)
        conn.timeout = self._timeout
        return conn


class _TimeoutSafeTransport(xmlrpc.client.SafeTransport):
    def __init__(self, timeout: float):
        super().__init__()
        self._timeout = timeout

    def make_connection(self, host):
        conn = super().make_connection(host)
        conn.timeout = self._timeout
        return conn

