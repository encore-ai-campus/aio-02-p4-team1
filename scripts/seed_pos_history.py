"""Load synthetic historical POS orders without replaying stock or accounting."""
import json
from collections import defaultdict
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from odoo import Command

assert env.cr.dbname == "convenience_demo"
data = json.loads(Path("/tmp/erpilot-sales.json").read_text(encoding="utf-8-sig"))
owner = env["res.users"].search([("login", "=", "store.manager@example.test")], limit=1)
owner.ensure_one()
company = owner.company_id
env = env(context={**env.context, "allowed_company_ids": [company.id], "lang": "en_US"})
configs = env["pos.config"]
register = configs.search([("name", "=", "ERPilot 편의점"), ("company_id", "=", company.id)], limit=1)
legacy = configs.browse(3).exists()
assert legacy.company_id == company
category = env["pos.category"].search([("name", "=", "편의점 상품")], limit=1)
if not category:
    category = env["pos.category"].create({"name": "편의점 상품"})
if not register:
    register = legacy.copy({"name": "ERPilot 편의점", "limit_categories": True,
                            "iface_available_categ_ids": [Command.set(category.ids)]})

legacy_names = {
    "CVS-001": "삼각김밥 참치마요", "CVS-007": "햄치즈 샌드위치",
    "CVS-009": "생수 500ml", "CVS-014": "바나나우유 240ml",
    "CVS-018": "초코 쿠키", "CVS-019": "컵라면 신라면",
}
products = {}
for item in data["products"]:
    model = env["product.product"]
    code = item["id"]
    product = model.search([("company_id", "=", company.id), ("default_code", "=", code)], limit=1)
    if not product and item["id"] in legacy_names:
        product = model.search([("company_id", "=", company.id), ("name", "=", legacy_names[item["id"]])], limit=1)
    if not product:
        product = model.create({
            "name": item["name"], "company_id": company.id, "type": "consu", "is_storable": True,
            "list_price": item["salePrice"], "standard_price": item["unitCost"],
        })
    product.write({"name": item["name"], "default_code": code, "available_in_pos": True,
                   "pos_categ_ids": [Command.link(category.id)]})
    product.with_context(lang="ko_KR").name = item["name"]
    products[item["id"]] = product

sessions = env["pos.session"]
history = sessions.search([("config_id", "=", register.id), ("state", "=", "closed")], limit=1)
if not history:
    history = sessions.create({"config_id": register.id, "user_id": owner.id, "state": "closed",
                               "start_at": min(row["soldOn"] for row in data["sales"]) + " 00:00:00",
                               "stop_at": max(row["soldOn"] for row in data["sales"]) + " 14:59:59"})
elif not history.stop_at:
    history.stop_at = max(row["soldOn"] for row in data["sales"]) + " 14:59:59"
daily = defaultdict(list)
for item in data["sales"]:
    if item["status"] == "DONE" and item["quantity"] > 0:
        daily[item["soldOn"]].append(item)
orders = env["pos.order"]
for day, rows in sorted(daily.items()):
    key = str(uuid5(NAMESPACE_URL, "erpilot/pos/" + day))
    if orders.search_count([("uuid", "=", key)], limit=1):
        continue
    lines = []
    total = 0
    for row in rows:
        product = products[row["productId"]]
        for quantity in (row["quantity"], -row["returns"]):
            if not quantity:
                continue
            subtotal = product.lst_price * quantity
            total += subtotal
            lines.append(Command.create({
                "product_id": product.id, "full_product_name": product.name,
                "qty": quantity, "price_unit": product.lst_price, "tax_ids": [Command.clear()],
                "price_subtotal": subtotal, "price_subtotal_incl": subtotal,
            }))
    orders.create({"session_id": history.id, "uuid": key, "date_order": day + " 03:00:00",
                   "state": "done", "amount_tax": 0, "amount_paid": total,
                   "amount_total": total, "amount_return": 0, "lines": lines})

legacy.write({"name": "기존 POS 거래 보관"})
legacy.with_context(lang="ko_KR").name = "기존 POS 거래 보관"
register.with_context(lang="ko_KR").name = "ERPilot 편의점"
orders.search([("session_id.config_id", "=", legacy.id), ("state", "=", "draft"),
               ("lines", "=", False), ("payment_ids", "=", False)]).unlink()
env["ir.config_parameter"].sudo().set_str(
    "erpilot.mock_sales.%s" % company.id, json.dumps(data, ensure_ascii=False))
env.cr.commit()
print("ERPILOT_POS", register.id, len(products), orders.search_count([("session_id", "=", history.id)]))
