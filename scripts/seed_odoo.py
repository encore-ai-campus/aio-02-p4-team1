"""Run in the Odoo shell against a demo database."""
import json
from pathlib import Path

snapshot = json.loads(Path("/tmp/erpilot-sales.json").read_text(encoding="utf-8-sig"))
owner = env["res.users"].search([("login", "=", "store.manager@example.test")], limit=1)
owner.ensure_one()
env["ir.config_parameter"].sudo().set_str(
    "erpilot.mock_sales.%s" % owner.company_id.id,
    json.dumps(snapshot, ensure_ascii=False),
)
env.cr.commit()
print("ERPILOT_SEEDED", len(snapshot["products"]), len(snapshot["sales"]))


