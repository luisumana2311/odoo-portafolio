# Run inside `odoo shell` (the `env` variable already exists):
#   docker compose exec -T odoo sh -c 'odoo shell -d demo --no-http --db_host "$HOST" --db_user "$USER" --db_password "$PASSWORD"' \
#     < scripts/odoo_shell/create_api_user.py
#   (exec skips the image entrypoint, so the DB credentials are passed by hand)
#
# Creates (or updates) the technical user the web form uses to talk to Odoo, with the minimum
# permissions it needs, plus the tag and source the leads get tagged with. It then generates a new
# API key, revoking the previous one, and prints it ONCE: copy it into .env as ODOO_API_KEY.
#
# Why an API key and not the password: it can be revoked on its own, it expires, and it can't be
# used to log in to the web interface.

import datetime

LOGIN = "api.formulario@demo.local"
KEY_NAME = "Formulario web de leasing"

Users = env["res.users"].with_context(active_test=False)
groups = env.ref("base.group_user") | env.ref("sales_team.group_sale_salesman_all_leads")

user = Users.search([("login", "=", LOGIN)], limit=1)
vals = {
    "name": "API Formulario Web",
    "login": LOGIN,
    "email": LOGIN,
    "group_ids": [(6, 0, groups.ids)],
    "active": True,
}
if user:
    user.write(vals)
else:
    user = Users.create(vals)

# Lookup data the form uses (created here so the API user doesn't need permission to create it).
tag = env["crm.tag"].search([("name", "=", "Leasing")], limit=1) or env["crm.tag"].create({"name": "Leasing"})
source = env["utm.source"].search([("name", "=", "Formulario web leasing")], limit=1) \
    or env["utm.source"].create({"name": "Formulario web leasing"})

ApiKeys = env["res.users.apikeys"].sudo()
ApiKeys.search([("user_id", "=", user.id), ("name", "=", KEY_NAME)])._remove()
expiration = datetime.datetime.now() + datetime.timedelta(days=365)
key = ApiKeys.with_user(user).sudo()._generate(None, KEY_NAME, expiration)
env.cr.commit()

print(f"API_USER_LOGIN={LOGIN}")
print(f"API_KEY={key}")
print(f"tag_id={tag.id} source_id={source.id} (expires {expiration:%Y-%m-%d})")
