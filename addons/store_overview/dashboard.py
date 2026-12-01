from odoo import http
from odoo.http import request
from werkzeug.exceptions import Forbidden


class StoreOverview(http.Controller):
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
