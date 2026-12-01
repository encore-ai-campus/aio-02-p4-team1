import json

from odoo import http
from odoo.http import request
from werkzeug.exceptions import Forbidden, ServiceUnavailable


class StoreOverview(http.Controller):
    @http.route(
        "/erpilot/sales-snapshot", type="http", auth="bearer",
        bearer_scope="erpilot_sales", methods=["GET"],
    )
    def sales_snapshot(self):
        if not request.env.user.has_group("purchase.group_purchase_user"):
            raise Forbidden()
        key = "erpilot.mock_sales.%s" % request.env.company.id
        snapshot = request.env["ir.config_parameter"].sudo().get_str(key)
        if not snapshot:
            raise ServiceUnavailable("ERPilot mock sales have not been loaded.")
        return request.make_json_response(json.loads(snapshot), headers=[("Cache-Control", "no-store")])

    @http.route("/store/overview", type="http", auth="user", website=True, methods=["GET"])
    def overview(self):
        env = request.env
        if not env.user.has_group("base.group_user") or not env.user.has_group("purchase.group_purchase_user"):
            raise Forbidden()
        company = env.company
        scope = [("company_id", "=", company.id)]
        orders = env["purchase.order"]
        receipts = env["stock.picking"]
        pending = None
        if receipts.has_access("read"):
            pending = receipts.search_count(scope + [
                ("picking_type_id.code", "=", "incoming"),
                ("state", "not in", ["done", "cancel", "draft"]),
            ])
        return request.render("store_overview.page", {
            "company": company,
            "quotes": orders.search_count(scope + [("state", "in", ["draft", "sent"])]),
            "confirmed": orders.search_count(scope + [("state", "=", "purchase")]),
            "pending": pending,
            "lines": env["purchase.order.line"].search(scope + [
                ("order_id.state", "=", "purchase"), ("display_type", "=", False),
            ], order="order_id desc, id desc", limit=10),
        })

