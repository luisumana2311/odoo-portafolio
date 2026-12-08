"""Create test users by role in Odoo via XML-RPC and check their permissions.

Idempotent: if a user already exists (by login) its groups are updated.

Usage:
    python scripts/setup_users.py

Reads its configuration from environment variables or the .env file at the repo root:
    ODOO_URL, ODOO_DB, ODOO_ADMIN_LOGIN, ODOO_ADMIN_PASSWORD, DEMO_USER_PASSWORD
"""

import os
import xmlrpc.client
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env(path: Path) -> None:
    """Load KEY=VALUE pairs from .env without overriding variables already set."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


load_env(ROOT / ".env")

URL = os.environ.get("ODOO_URL", "http://localhost:8069")
DB = os.environ.get("ODOO_DB", "demo")
ADMIN_LOGIN = os.environ.get("ODOO_ADMIN_LOGIN", "admin")
ADMIN_PASSWORD = os.environ.get("ODOO_ADMIN_PASSWORD", "admin")
USER_PASSWORD = os.environ.get("DEMO_USER_PASSWORD")
if not USER_PASSWORD:
    raise SystemExit("Set DEMO_USER_PASSWORD in .env (see .env.example)")

# Role -> groups (XML IDs). Each one mirrors a typical position at an auto dealer / fleet company.
USERS = [
    {
        "login": "vendedor@demo.local",
        "name": "Ana Vendedora",
        "role": "Sales rep: only their own leads and quotations",
        "groups": ["base.group_user", "sales_team.group_sale_salesman"],
    },
    {
        "login": "gerente.ventas@demo.local",
        "name": "Bruno Gerente",
        "role": "Sales manager: the whole team's pipeline and settings",
        "groups": ["base.group_user", "sales_team.group_sale_manager"],
    },
    {
        "login": "cobros@demo.local",
        "name": "Carla Cobros",
        "role": "Billing / receivables: invoices and payments, no sales",
        "groups": ["base.group_user", "account.group_account_invoice"],
    },
    {
        "login": "flota@demo.local",
        "name": "Diego Flota",
        "role": "Fleet manager: vehicles, contracts and services",
        "groups": ["base.group_user", "fleet.fleet_group_manager"],
    },
]

# Models whose access is checked for each user.
CHECK_MODELS = {
    "crm.lead": "Leads",
    "sale.order": "Sales orders",
    "account.move": "Invoices/journal entries",
    "fleet.vehicle": "Vehicles",
}

LEADS_FOR_SALES_REP = 5


def connect(login: str, password: str):
    common = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/common")
    uid = common.authenticate(DB, login, password, {})
    if not uid:
        raise SystemExit(f"Could not authenticate as {login}")
    models = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/object", allow_none=True)

    def call(model, method, *args, **kwargs):
        return models.execute_kw(DB, uid, password, model, method, list(args), kwargs)

    return uid, call


def group_id(call, xmlid: str) -> int:
    module, name = xmlid.split(".")
    rec = call("ir.model.data", "search_read",
               [["module", "=", module], ["name", "=", name], ["model", "=", "res.groups"]],
               fields=["res_id"], limit=1)
    if not rec:
        raise SystemExit(f"Group not found: {xmlid} (is the module installed?)")
    return rec[0]["res_id"]


def upsert_users(call) -> dict:
    ids = {}
    for u in USERS:
        groups = [group_id(call, x) for x in u["groups"]]
        vals = {"name": u["name"], "login": u["login"], "email": u["login"],
                "group_ids": [(6, 0, groups)]}
        found = call("res.users", "search", [["login", "=", u["login"]]],
                     context={"active_test": False})
        if found:
            call("res.users", "write", found, {**vals, "active": True})
            ids[u["login"]] = found[0]
            print(f"  updated  {u['login']}")
        else:
            vals["password"] = USER_PASSWORD
            ids[u["login"]] = call("res.users", "create", vals)
            print(f"  created  {u['login']}")
    return ids


def assign_leads(call, user_id: int) -> None:
    """Give the sales rep a few leads so the 'own documents' rule shows something."""
    already = call("crm.lead", "search_count", [["user_id", "=", user_id]])
    if already >= LEADS_FOR_SALES_REP:
        return
    leads = call("crm.lead", "search", [["user_id", "!=", user_id]],
                 limit=LEADS_FOR_SALES_REP - already, order="id")
    call("crm.lead", "write", leads, {"user_id": user_id})


def visible_count(call, model: str) -> str:
    try:
        return str(call(model, "search_count", []))
    except xmlrpc.client.Fault as e:
        if "AccessError" in e.faultString or "access" in e.faultString.lower():
            return "no access"
        raise


def main() -> None:
    print(f"Odoo {URL} / db '{DB}'")
    _, admin = connect(ADMIN_LOGIN, ADMIN_PASSWORD)

    print("Users:")
    ids = upsert_users(admin)
    assign_leads(admin, ids["vendedor@demo.local"])

    print("\nPermission check (records visible per model):")
    rows = [("admin", {m: visible_count(admin, m) for m in CHECK_MODELS})]
    for u in USERS:
        _, call = connect(u["login"], USER_PASSWORD)
        rows.append((u["login"], {m: visible_count(call, m) for m in CHECK_MODELS}))

    width = max(len(r[0]) for r in rows)
    header = "user".ljust(width) + "".join(f" | {label:>24}" for label in CHECK_MODELS.values())
    print(header)
    print("-" * len(header))
    for login, counts in rows:
        print(login.ljust(width) + "".join(f" | {counts[m]:>24}" for m in CHECK_MODELS))


if __name__ == "__main__":
    main()
