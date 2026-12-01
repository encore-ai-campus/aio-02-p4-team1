import base64
import hashlib
import hmac
import json
import math
from calendar import monthrange
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from odoo import fields, http
from odoo.http import request
from werkzeug.exceptions import BadRequest, Conflict, Forbidden, ServiceUnavailable


def read_pos_sales(env, data, today):
    zone = ZoneInfo("Asia/Seoul")
    utc = ZoneInfo("UTC")
    end = today.replace(day=1)
    months = []
    start = end
    for _ in range(3):
        start = (start - timedelta(days=1)).replace(day=1)
        months.append(start.strftime("%Y-%m"))

    def utc_midnight(day):
        return datetime.combine(day, time.min, zone).astimezone(utc).replace(tzinfo=None)

    register = env["pos.config"].search([
        ("company_id", "=", env.company.id), ("name", "=", "ERPilot 편의점"),
    ], limit=2)
    if len(register) != 1:
        raise ServiceUnavailable("ERPilot POS register could not be identified.")
    product_ids = {item["odooProductId"]: item["id"] for item in data["products"] if "odooProductId" in item}
    lines = env["pos.order.line"].search([
        ("order_id.session_id.config_id", "=", register.id),
        ("order_id.state", "in", ["paid", "done", "invoiced"]),
        ("order_id.date_order", ">=", utc_midnight(start)),
        ("order_id.date_order", "<", utc_midnight(end)),
        ("product_id", "in", list(product_ids)),
    ], order="id")
    data.update(asOf=today.isoformat(), months=months, salesSource="Odoo POS", sales=[
        {"id": line.id, "productId": product_ids[line.product_id.id],
         "soldOn": line.order_id.date_order.replace(tzinfo=utc).astimezone(zone).date().isoformat(),
         "status": "DONE", "quantity": max(line.qty, 0), "returns": max(-line.qty, 0)}
        for line in lines
    ])


def snapshot(env):
    params = env["ir.config_parameter"].sudo()
    value = params.get_str("erpilot.mock_sales.%s" % env.company.id)
    if not value:
        raise ServiceUnavailable("Mock sales have not been loaded.")
    data = {"products": json.loads(value)["products"]}
    products = env["product.product"].with_context(lang="ko_KR")
    now = fields.Datetime.now()
    for item in data["products"]:
        product = products.search([
            ("default_code", "=", item["id"]), ("is_storable", "=", True),
            ("company_id", "in", [False, env.company.id]),
        ], limit=2)
        item.update(available=None, confirmedIncoming=None, unitCost=None)
        if len(product) != 1:
            item["reviewReason"] = "Odoo 상품 매핑 필요"
            continue
        item["odooProductId"] = product.id
        item["name"] = product.name
        item["available"] = max(product.free_qty, 0)
        sellers = product.seller_ids.filtered(lambda seller:
            seller.company_id.id in (False, env.company.id)
            and seller.currency_id == env.company.currency_id
            and (not seller.product_id or seller.product_id == product)
            and seller.uom_id == product.uom_id
            and (not seller.date_start or seller.date_start <= now.date())
            and (not seller.date_end or seller.date_end >= now.date()))
        if len(sellers) != 1:
            item["reviewReason"] = "Odoo 공급업체 또는 단가 확인 필요"
            continue
        seller = sellers[0]
        item.update(vendorId=seller.partner_id.id, unitCost=seller.price_discounted,
                    leadDays=seller.delay, salePrice=product.lst_price,
                    minimum=max(item["minimum"], math.ceil(seller.min_qty)))
        lines = env["purchase.order.line"].search([
            ("company_id", "=", env.company.id), ("product_id", "=", product.id),
            ("order_id.state", "=", "purchase"),
            ("date_planned", ">=", now),
            ("date_planned", "<=", now + timedelta(days=seller.delay + 2)),
        ])
        item["confirmedIncoming"] = sum(max(0, line.uom_id._compute_quantity(
            line.product_qty - line.qty_received, product.uom_id, round=False)) for line in lines)
    read_pos_sales(env, data, now.replace(tzinfo=ZoneInfo("UTC")).astimezone(ZoneInfo("Asia/Seoul")).date())
    return data


def signature(env, content):
    secret = env["ir.config_parameter"].sudo().get_str("database.secret")
    if not secret:
        raise ServiceUnavailable("Approval signing is unavailable.")
    return hmac.new(secret.encode(), content, hashlib.sha256).hexdigest()


class Replenishment(http.Controller):
    @http.route("/erpilot/live-inventory", type="http", auth="bearer",
                bearer_scope="erpilot_sales", methods=["GET"])
    def live_inventory(self):
        env = request.env
        if not env.user.has_group("purchase.group_purchase_user"):
            raise Forbidden()
        data = snapshot(env)
        sales_hash = hashlib.sha256(json.dumps(data["sales"], sort_keys=True).encode()).hexdigest()
        for item in data["products"]:
            if item.get("reviewReason"):
                continue
            body = json.dumps({
                "company": env.company.id, "item": item.copy(), "asOf": data["asOf"], "salesHash": sales_hash,
                "expires": int((fields.Datetime.now() + timedelta(hours=2)).timestamp()),
            }, ensure_ascii=False, sort_keys=True).encode()
            item["approvalToken"] = base64.urlsafe_b64encode(body).decode() + "." + signature(env, body)
        return request.make_json_response(data, headers=[("Cache-Control", "no-store")])

    @http.route("/erpilot/approved-draft", type="http", auth="bearer",
                bearer_scope="erpilot_approval", methods=["POST"], csrf=False)
    def approved_draft(self):
        env = request.env
        if not env.user.has_group("purchase.group_purchase_user"):
            raise Forbidden()
        try:
            payload = request.get_json_data()
            if payload["decision"] != "APPROVE":
                raise ValueError()
            token, digest = payload["approvalToken"].split(".", 1)
            body = base64.urlsafe_b64decode(token)
            if not hmac.compare_digest(signature(env, body), digest):
                raise ValueError()
            approval = json.loads(body)
            item = approval["item"]
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise BadRequest("Invalid approval.") from error
        if approval["company"] != env.company.id:
            raise Forbidden()
        origin = "ERPilot " + digest
        orders = env["purchase.order"]
        # Serialize approval attempts per company and product, including across distinct tokens.
        env.cr.execute("SELECT pg_advisory_xact_lock(%s, %s)", (env.company.id, item["odooProductId"]))
        existing = orders.search([("company_id", "=", env.company.id), ("origin", "=", origin)], limit=1)
        if existing:
            return request.make_json_response({"order": existing.name, "id": existing.id, "reused": True})
        if fields.Datetime.now().timestamp() > approval["expires"]:
            raise Conflict("Approval expired; run the recommendation again.")
        current = snapshot(env)
        fresh = next((row for row in current["products"] if row["id"] == item["id"]), None)
        sales_hash = hashlib.sha256(json.dumps(current["sales"], sort_keys=True).encode()).hexdigest()
        if fresh != item or current["asOf"] != approval["asOf"] or sales_hash != approval["salesHash"]:
            raise Conflict("Inventory or purchase terms changed; request a fresh approval.")
        months = current["months"][:2]
        averages = []
        for month in months:
            records = [row for row in current["sales"] if row["productId"] == item["id"]
                       and row["soldOn"].startswith(month)]
            if not records:
                raise Conflict("Missing product sales history.")
            year, number = map(int, month.split("-"))
            averages.append(sum(row["quantity"] - row["returns"] for row in records
                                if row["status"] == "DONE") / monthrange(year, number)[1])
        target = math.ceil((0.7 * averages[0] + 0.3 * averages[1]) * (item["leadDays"] + 2))
        required = math.ceil(target - item["available"] - item["confirmedIncoming"])
        quantity = math.ceil(max(required, item["minimum"]) / item["multiple"]) * item["multiple"]
        if required <= 0 or type(payload.get("quantity")) is not int or payload["quantity"] != quantity:
            raise Conflict("Approved quantity does not match the current recommendation.")
        if env["purchase.order.line"].search_count([
            ("company_id", "=", env.company.id), ("product_id", "=", item["odooProductId"]),
            ("order_id.state", "in", ["draft", "sent", "to approve"]),
        ], limit=1):
            raise Conflict("An open purchase draft already contains this product.")
        product = env["product.product"].browse(item["odooProductId"])
        order = orders.create({
            "partner_id": item["vendorId"], "company_id": env.company.id,
            "currency_id": env.company.currency_id.id, "origin": origin,
            "order_line": [(0, 0, {
                "product_id": product.id, "name": product.display_name, "uom_id": product.uom_id.id,
                "product_qty": quantity, "price_unit": item["unitCost"],
                "date_planned": fields.Datetime.now() + timedelta(days=item["leadDays"]),
            })],
        })
        return request.make_json_response({"order": order.name, "id": order.id, "state": order.state})
