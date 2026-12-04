"""Remove local credentials from the disposable Odoo database copy before release.

Run only against erpilot_share_720_20261203 after duplicating convenience_demo.
This script is not for the live source database or a teammate's restored database.
"""

import secrets


TARGET_DB = "erpilot_share_720_20261203"
if env.cr.dbname != TARGET_DB:
    raise RuntimeError("Refusing to sanitize database other than %s" % TARGET_DB)

def sudo_model(model_name):
    return env[model_name].sudo()


counts = {}

# Drop all user-scoped API keys from the share copy.
if "res.users.apikeys" in env.registry.models:
    api_keys = sudo_model("res.users.apikeys").search([])
    counts["user_api_keys_removed"] = len(api_keys)
    api_keys.unlink()
else:
    counts["user_api_keys_removed"] = 0

# A local demo account is useful after restore; the README tells each teammate to change it.
internal_users = sudo_model("res.users").search([("share", "=", False)])
internal_users.with_context(no_reset_password=True).write({"password": "1"})
counts["internal_user_passwords_reset"] = len(internal_users)

# Replace the per-instance signing secret and remove any integration-like values.
parameter_model = sudo_model("ir.config_parameter")
parameters = parameter_model.search([])
secret_patterns = (
    "api_key", "apikey", "access_token", "refresh_token", "client_secret", "webhook",
    "discord", "anthropic", "openai", "n8n", "credential", "smtp", "imap", "password",
)
removed_parameters = 0
database_secret_updated = False
for parameter in parameters:
    key = (parameter.key or "").casefold()
    if key == "database.secret":
        parameter.write({"value": secrets.token_urlsafe(32)})
        database_secret_updated = True
    elif key == "database.is_neutralized":
        continue
    elif any(pattern in key for pattern in secret_patterns):
        parameter.unlink()
        removed_parameters += 1
if not database_secret_updated:
    parameter_model.create({"key": "database.secret", "value": secrets.token_urlsafe(32)})
    database_secret_updated = True
counts["integration_parameters_removed"] = removed_parameters
counts["database_signing_secret_rotated"] = database_secret_updated

# Odoo's --neutralize already disables these services. Clear their credential fields too.
if "ir.mail_server" in env.registry.models:
    mail_model = sudo_model("ir.mail_server")
    mail_fields = mail_model._fields
    mail_values = {field: False for field in ("active", "smtp_user", "smtp_pass") if field in mail_fields}
    mail_servers = mail_model.search([])
    if mail_values:
        mail_servers.write(mail_values)
    counts["mail_servers_disabled"] = len(mail_servers)

if "fetchmail.server" in env.registry.models:
    fetch_model = sudo_model("fetchmail.server")
    fetch_fields = fetch_model._fields
    fetch_values = {field: False for field in ("active", "user", "password") if field in fetch_fields}
    fetch_servers = fetch_model.search([])
    if fetch_values:
        fetch_servers.write(fetch_values)
    counts["fetchmail_servers_disabled"] = len(fetch_servers)

for model_name in ("auth.oauth.provider", "payment.provider"):
    if model_name not in env.registry.models:
        continue
    model = sudo_model(model_name)
    values = {}
    for field_name, field in model._fields.items():
        lowered = field_name.casefold()
        sensitive = any(token in lowered for token in ("secret", "password", "api_key", "access_token", "private_key"))
        if sensitive and not field.compute and not field.readonly and not field.required and field.type in ("char", "text", "binary"):
            values[field_name] = False
    if model_name == "auth.oauth.provider" and "enabled" in model._fields:
        values["enabled"] = False
    records = model.search([])
    if values:
        records.write(values)
    counts[model_name.replace(".", "_") + "_sanitized"] = len(records)

env.flush_all()
print("SANITIZED_TEAM_COPY " + repr(counts))
env.cr.commit()
