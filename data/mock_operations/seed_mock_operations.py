"""Odoo 20 shell script: deterministic mock expiry, vendor bills, and promotions.

Run this file by feeding it to ``odoo shell``. The default mode is read-only.
Writes require both ERPILOT_MOCK_APPLY=1 and ERPILOT_MOCK_COMMIT=1.
"""

import csv
import hashlib
import json
import os
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from pathlib import Path

from odoo import Command


VERSION = "2026-12-03-v1"
MARKER = "erpilot.mock_operations.seed_version"
DATA_DIR = Path(os.environ.get("ERPILOT_MOCK_DATA_DIR", "/tmp/erpilot_mock_operations"))
OUTPUT_DIR = Path(os.environ.get("ERPILOT_MOCK_OUTPUT_DIR", "/tmp/erpilot_mock_ops_output"))
TARGET_DB = os.environ.get("ERPILOT_MOCK_TARGET_DB", "convenience_demo")
AS_OF = date.fromisoformat(os.environ.get("ERPILOT_MOCK_AS_OF", "2026-12-03"))
APPLY = os.environ.get("ERPILOT_MOCK_APPLY") == "1"
COMMIT = os.environ.get("ERPILOT_MOCK_COMMIT") == "1"


def read_rows(filename):
    with (DATA_DIR / filename).open("r", encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def stable_days(product, low, high):
    code = product.default_code or str(product.id)
    digest = hashlib.sha256(code.encode("utf-8")).digest()
    return low + int.from_bytes(digest[:4], "big") % (high - low + 1)


def match_shelf_rule(product, rules):
    template = product.product_tmpl_id
    name = (template.name or "").casefold()
    category_names = {category.name for category in template.pos_categ_ids}
    for rule in rules:
        match_type = rule["match_type"]
        match = rule["match"]
        if match_type == "name_contains" and any(token.casefold() in name for token in match.split("|")):
            return rule
        if match_type == "pos_category" and match in category_names:
            return rule
    return None


def is_category(product, category_name):
    return category_name in {category.name for category in product.product_tmpl_id.pos_categ_ids}


def kst_midnight_as_utc(day):
    # Odoo stores naive UTC datetimes. KST midnight is 15:00 UTC on the prior day.
    return datetime.combine(day, time(15, 0)) - timedelta(days=1)


def kst_end_of_day_as_utc(day):
    # 23:59:59 KST on ``day``.
    return datetime.combine(day, time(14, 59, 59))


def kst_noon_as_utc(day):
    # Keeps the Odoo-rendered expiry calendar date aligned with the Korean date.
    return datetime.combine(day, time(3, 0))


def csv_export(filename, rows, headers):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with (OUTPUT_DIR / filename).open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=headers, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def run_seed():
    if env.cr.dbname != TARGET_DB:
        raise RuntimeError(
            "Target DB mismatch: connected to %s, expected %s" % (env.cr.dbname, TARGET_DB)
        )
    if env.cr.dbname not in {"convenience_demo", "convenience_mock_validation", "erpilot_demo"}:
        raise RuntimeError("Database name is not on the mock-data allowlist: %s" % env.cr.dbname)

    parameters = env["ir.config_parameter"].sudo()
    marker_record = parameters.search([("key", "=", MARKER)], limit=1)
    existing_version = marker_record.value if marker_record else False
    if existing_version == VERSION:
        print("ALREADY_APPLIED version=%s; no changes made" % VERSION)
        env.cr.rollback()
        return
    if existing_version:
        raise RuntimeError("Another mock-data seed version is present: %s" % existing_version)

    shelf_rules = read_rows("shelf_life_rules.csv")
    invoice_scenarios = read_rows("mock_invoice_scenarios.csv")
    campaigns = read_rows("promotion_campaigns.csv")

    templates = env["product.template"].search([
        ("sale_ok", "=", True),
        ("available_in_pos", "=", True),
        ("is_storable", "=", True),
    ])
    if len(templates) != 720:
        raise RuntimeError("Expected 720 eligible saleable products; found %s" % len(templates))
    products = templates.mapped("product_variant_id")
    fresh_products = products.filtered(lambda product: is_category(product, "Fresh Food"))
    if len(fresh_products) != 100:
        raise RuntimeError("Expected 100 Fresh Food products; found %s" % len(fresh_products))

    all_target_lots = env["stock.lot"].search([("name", "like", "PYA-%"), ("product_id", "in", products.ids)])
    existing_mock_bills = env["account.move"].search([
        ("move_type", "=", "in_invoice"),
        ("ref", "like", "MOCK-EINV-2026-12-03-%"),
    ])
    existing_mock_prices = env["product.pricelist"].search([("name", "like", "[모의]%")])
    if all_target_lots or existing_mock_bills or existing_mock_prices:
        raise RuntimeError("Mock records already exist without the matching version marker; refusing to duplicate")

    # The login user's default company can differ from the convenience-store company.
    # Anchor the dataset to the known existing PO and derive all company-scoped records from it.
    purchase_order = env["purchase.order"].search([("name", "=", "P00014")], limit=1)
    if not purchase_order or not purchase_order.order_line:
        raise RuntimeError("Expected P00014 with at least one line for invoice scenarios")
    company = purchase_order.company_id
    po_line = purchase_order.order_line.filtered(lambda line: line.product_id)[:1]
    if not po_line:
        raise RuntimeError("P00014 does not have a product line")
    if round(po_line.product_qty) != 24 or round(po_line.price_unit) != 950:
        raise RuntimeError("P00014 changed: expected 24 units at KRW 950")

    inventory_location = env["stock.location"].search([
        ("complete_name", "=", "CVS/재고"),
        ("usage", "=", "internal"),
        ("company_id", "=", company.id),
    ], limit=1)
    if not inventory_location:
        raise RuntimeError("Could not find the CVS/재고 internal location for this company")

    fresh_quants = env["stock.quant"].search([
        ("product_id", "in", fresh_products.ids),
        ("location_id.usage", "=", "internal"),
    ])
    if any(quant.location_id != inventory_location for quant in fresh_quants):
        elsewhere = sorted({quant.location_id.complete_name for quant in fresh_quants if quant.location_id != inventory_location})
        raise RuntimeError("Fresh Food inventory exists outside CVS/재고; refusing to move it: %s" % elsewhere)
    if any(quant.reserved_quantity for quant in fresh_quants):
        raise RuntimeError("Reserved Fresh Food stock exists; refusing to rebalance reserved inventory")
    if any(quant.lot_id for quant in fresh_quants):
        raise RuntimeError("Fresh Food already has lot-tracked inventory; refusing to reassign it")

    total_before = defaultdict(float)
    for quant in fresh_quants:
        total_before[quant.product_id.id] += quant.quantity

    policy = {}
    for product in products:
        rule = match_shelf_rule(product, shelf_rules)
        if not rule:
            continue
        low, high = int(rule["shelf_days_min"]), int(rule["shelf_days_max"])
        policy[product.id] = {
            "product": product,
            "rule": rule,
            "days": stable_days(product, low, high),
            "tracking": rule["tracking"],
        }
    if len(policy) != 610:
        raise RuntimeError("Expected shelf-life rules for 610 food products; matched %s" % len(policy))

    near_expiry_candidates = sorted(
        [
            policy[product.id]
            for product in fresh_products
            if total_before.get(product.id, 0) > 0
            and policy[product.id]["days"] >= 2
        ],
        key=lambda entry: (entry["product"].default_code or "", entry["product"].id),
    )
    if len(near_expiry_candidates) < 12:
        raise RuntimeError("Need 12 stocked Fresh Food products with at least two shelf days")
    near_expiry = near_expiry_candidates[:12]
    near_expiry_ids = {entry["product"].id for entry in near_expiry}

    # POS history is read only; recent daily sales determine how much is placed in newer lots.
    order_start = datetime.combine(AS_OF - timedelta(days=30), time(0, 0))
    order_end = datetime.combine(AS_OF + timedelta(days=1), time(0, 0))
    pos_lines = env["pos.order.line"].search([
        ("product_id", "in", fresh_products.ids),
        ("order_id.state", "in", ["paid", "done", "invoiced"]),
        ("order_id.date_order", ">=", order_start),
        ("order_id.date_order", "<", order_end),
    ])
    recent_sales = defaultdict(float)
    for line in pos_lines:
        recent_sales[line.product_id.id] += max(0.0, line.qty)

    sale_line_count_before = env["pos.order.line"].search_count([
        ("order_id.state", "in", ["paid", "done", "invoiced"]),
    ])
    posted_bill_count_before = env["account.move"].search_count([
        ("move_type", "=", "in_invoice"), ("state", "=", "posted"),
    ])
    po_received_before = po_line.qty_received
    po_invoiced_before = po_line.qty_invoiced

    summary = {
        "version": VERSION,
        "target_db": env.cr.dbname,
        "as_of": AS_OF.isoformat(),
        "eligible_products": len(templates),
        "shelf_life_products": len(policy),
        "fresh_lot_tracked_products": len(fresh_products),
        "fresh_on_hand_units_before": round(sum(total_before.values()), 4),
        "near_expiry_products": len(near_expiry),
        "mock_vendor_bill_scenarios": len(invoice_scenarios),
        "promotion_campaigns": len(campaigns),
        "mode": "apply" if APPLY else "dry_run",
        "commit": COMMIT,
    }
    if not APPLY:
        print("DRY_RUN " + json.dumps(summary, ensure_ascii=False, sort_keys=True))
        env.cr.rollback()
        return

    try:
        # First remove untracked balances through Odoo inventory adjustments, before enabling lot tracking.
        for quant in fresh_quants:
            quant.inventory_quantity = 0
        if fresh_quants:
            fresh_quants.with_context(inventory_mode=True).action_apply_inventory()

        for entry in policy.values():
            template = entry["product"].product_tmpl_id
            values = {
                "use_expiration_date": True,
                "expiration_time": entry["days"],
            }
            if entry["tracking"] == "lot":
                values["tracking"] = "lot"
                values["alert_time"] = 1
            template.write(values)

        # The translated Char value is localized by the user's Korean interface,
        # so detect the standard strategy by its stable label as well as its key.
        fefo = env["product.removal"].search([]).filtered(
            lambda strategy: "FEFO" in (strategy.name or "").upper()
            or (strategy.method or "").casefold() in {"fefo", "선한선출"}
        )[:1]
        if not fefo:
            raise RuntimeError("Odoo FEFO removal strategy is unavailable")
        fresh_inventory_categories = fresh_products.mapped("product_tmpl_id.categ_id")
        if len(fresh_inventory_categories) != 1:
            raise RuntimeError("Expected Fresh Food to map to one inventory category")
        fresh_inventory_categories.write({"removal_strategy_id": fefo.id})

        lot_output = []
        lot_expiry_by_product = defaultdict(list)
        quant_model = env["stock.quant"]
        lot_model = env["stock.lot"]
        for product in sorted(fresh_products, key=lambda p: (p.default_code or "", p.id)):
            quantity = total_before.get(product.id, 0.0)
            if quantity <= 0:
                continue
            shelf_days = policy[product.id]["days"]
            day_sales = recent_sales.get(product.id, 0.0) / 30.0
            first_chunk = min(quantity, max(1.0, round(day_sales)))
            chunks = [first_chunk]
            remainder = quantity - first_chunk
            if remainder > 0:
                second_chunk = min(remainder, max(1.0, round(day_sales * 0.6)))
                chunks.append(second_chunk)
                remainder -= second_chunk
            if remainder > 0:
                chunks.append(remainder)

            near_target = product.id in near_expiry_ids
            lot_count = len(chunks)
            oldest_age = shelf_days - 1 if near_target else min(lot_count - 1, shelf_days - 1)
            for index, lot_quantity in enumerate(chunks):
                age_days = min(index, oldest_age)
                received_date = AS_OF - timedelta(days=age_days)
                expiry_date = received_date + timedelta(days=shelf_days)
                code = product.default_code or "ID%s" % product.id
                lot_name = "PYA-%s-%s-L%s" % (code, received_date.strftime("%Y%m%d"), index + 1)
                lot = lot_model.create({
                    "name": lot_name,
                    "product_id": product.id,
                    "company_id": company.id,
                    "expiration_date": kst_noon_as_utc(expiry_date),
                })
                quant = quant_model.with_context(inventory_mode=True).create({
                    "product_id": product.id,
                    "location_id": inventory_location.id,
                    "lot_id": lot.id,
                    "inventory_quantity": lot_quantity,
                })
                quant.action_apply_inventory()
                # Odoo creates the stock move through the inventory adjustment. For this
                # synthetic opening balance, store its simulated inbound date on the quant.
                quant.with_context(inventory_mode=False).write({
                    "in_date": datetime.combine(received_date, time(0, 0)),
                })
                lot_expiry_by_product[product.id].append(expiry_date)
                lot_output.append({
                    "product_code": product.default_code or "",
                    "product_name": product.display_name,
                    "product_id": product.id,
                    "location": inventory_location.complete_name,
                    "lot_name": lot.name,
                    "lot_id": lot.id,
                    "quantity": lot_quantity,
                    "recent_daily_sales_30d": round(day_sales, 4),
                    "received_date": received_date.isoformat(),
                    "expiration_date_kst": expiry_date.isoformat(),
                    "near_expiry_seed": near_target,
                })

        # Keep the existing PO's invoiced quantity unchanged. Bills reference P00014 in
        # invoice_origin; the CSV carries its line ID for comparison without changing PO state.
        account_move = env["account.move"].with_company(company)
        purchase_journal = env["account.journal"].search([
            ("type", "=", "purchase"), ("company_id", "=", company.id),
        ], limit=1)
        if not purchase_journal:
            raise RuntimeError("Purchase journal not found for the target company")
        product = po_line.product_id
        company_product = product.with_company(company)
        expense_account = company_product.property_account_expense_id or company_product.categ_id.property_account_expense_categ_id
        if not expense_account:
            raise RuntimeError("Expense account is missing for P00014 product")
        invoice_output = []
        created_bills = account_move.browse()
        for scenario in invoice_scenarios:
            quantity = float(scenario["quantity"])
            unit_price = float(scenario["unit_price_krw"])
            note = (
                "<p><strong>모의 문서 · 실제 세금계산서가 아니며 발행·전송·게시되지 않았습니다.</strong></p>"
                "<p>시나리오: %s / 연결 발주: %s / 발행자 식별자: MOCK-SUP-REG-001 / "
                "매입자 식별자: MOCK-BUY-REG-001</p>" % (scenario["scenario_id"], purchase_order.name)
            )
            line_values = {
                "product_id": product.id,
                "name": "%s · %s" % (product.display_name, scenario["scenario_id"]),
                "quantity": quantity,
                "price_unit": unit_price,
                "account_id": expense_account.id,
                "tax_ids": [Command.set(po_line.tax_ids.ids)],
            }
            bill = account_move.create({
                "move_type": "in_invoice",
                "company_id": company.id,
                "currency_id": purchase_order.currency_id.id,
                "partner_id": purchase_order.partner_id.id,
                "journal_id": purchase_journal.id,
                "invoice_date": AS_OF,
                "invoice_date_due": AS_OF + timedelta(days=30),
                "ref": scenario["invoice_ref"],
                "invoice_origin": purchase_order.name,
                "narration": note,
                "auto_post": "no",
                "invoice_line_ids": [Command.create(line_values)],
            })
            created_bills |= bill
            invoice_output.append({
                "scenario_id": scenario["scenario_id"],
                "document_type": "모의 매입 청구서·세금계산서 이상징후 사례",
                "invoice_ref": bill.ref,
                "move_id": bill.id,
                "state": bill.state,
                "written_date": bill.invoice_date.isoformat() if bill.invoice_date else "",
                "due_date": bill.invoice_date_due.isoformat() if bill.invoice_date_due else "",
                "issue_status": "초안·미발행",
                "issued_date": "",
                "transmission_status": "미전송",
                "transmitted_at": "",
                "vendor": purchase_order.partner_id.display_name,
                "buyer": company.display_name,
                "vendor_partner_id": purchase_order.partner_id.id,
                "purchase_order": purchase_order.name,
                "purchase_order_line_id": po_line.id,
                "product_code": product.default_code or "",
                "quantity": quantity,
                "unit_price_krw": unit_price,
                "supply_amount_krw": round(bill.amount_untaxed, 2),
                "vat_amount_krw": round(bill.amount_tax, 2),
                "total_amount_krw": round(bill.amount_total, 2),
                "vat_rate_percent": sum(po_line.tax_ids.mapped("amount")),
                "fake_seller_registration_id": "MOCK-SUP-REG-001",
                "fake_buyer_registration_id": "MOCK-BUY-REG-001",
                "expected_issue": scenario["expected_issue"],
            })

        currency = env["res.currency"].search([("name", "=", "KRW")], limit=1)
        if not currency:
            raise RuntimeError("KRW currency is missing")
        pricelist_model = env["product.pricelist"]
        item_model = env["product.pricelist.item"]
        promotion_output = []
        created_pricelists = pricelist_model.browse()
        product_by_category = {
            category: sorted(
                products.filtered(lambda p: is_category(p, category)),
                key=lambda p: (p.default_code or "", p.id),
            )
            for category in ["음료", "과자/스낵류", "냉동"]
        }
        for campaign in campaigns:
            selector = campaign["selector"]
            count = int(campaign["selection_count"])
            if selector == "near_expiry":
                chosen = [entry["product"] for entry in near_expiry[:count]]
            elif selector.startswith("category:"):
                category = selector.split(":", 1)[1]
                chosen = product_by_category[category][:count]
            else:
                raise RuntimeError("Unknown promotion selector: %s" % selector)
            if len(chosen) != count:
                raise RuntimeError("Campaign %s selected %s products, expected %s" % (campaign["campaign_id"], len(chosen), count))

            campaign_name = "[모의] %s %s" % (campaign["campaign_id"], AS_OF.isoformat())
            pricelist = pricelist_model.create({
                "name": campaign_name,
                "currency_id": currency.id,
                "company_id": company.id,
                "active": True,
            })
            created_pricelists |= pricelist
            start_day = AS_OF + timedelta(days=int(campaign["start_offset_days"]))
            ordinary_end_day = AS_OF + timedelta(days=int(campaign["end_offset_days"]))
            discount = float(campaign["discount_percent"])
            for selected in chosen:
                end_day = ordinary_end_day
                if selector == "near_expiry":
                    expiries = lot_expiry_by_product.get(selected.id, [])
                    if not expiries:
                        raise RuntimeError("Near-expiry campaign product has no seeded lot")
                    end_day = min(end_day, min(expiries) - timedelta(days=1))
                if end_day < start_day:
                    raise RuntimeError("Campaign ends before it starts for %s" % selected.default_code)
                item = item_model.create({
                    "pricelist_id": pricelist.id,
                    "applied_on": "0_product_variant",
                    "product_id": selected.id,
                    "compute_price": "discount",
                    "price_discount": discount,
                    "base": "list_price",
                    "min_quantity": 1,
                    "date_start": kst_midnight_as_utc(start_day),
                    "date_end": kst_end_of_day_as_utc(end_day),
                })
                promotion_output.append({
                    "campaign_id": campaign["campaign_id"],
                    "pricelist_name": pricelist.name,
                    "pricelist_id": pricelist.id,
                    "item_id": item.id,
                    "product_code": selected.default_code or "",
                    "product_name": selected.display_name,
                    "discount_percent": discount,
                    "start_date_kst": start_day.isoformat(),
                    "end_date_kst": end_day.isoformat(),
                    "discount_reason": campaign["discount_reason"],
                    "assigned_to_pos": False,
                })

        env.flush_all()
        errors = []
        for product in fresh_products:
            new_total = sum(env["stock.quant"].search([
                ("product_id", "=", product.id),
                ("location_id", "=", inventory_location.id),
            ]).mapped("quantity"))
            old_total = total_before.get(product.id, 0.0)
            if abs(new_total - old_total) > 0.0001:
                errors.append("%s: %.4f -> %.4f" % (product.default_code, old_total, new_total))
        if errors:
            raise RuntimeError("Fresh on-hand quantity changed: " + "; ".join(errors[:10]))
        if created_bills.filtered(lambda bill: bill.state != "draft"):
            raise RuntimeError("At least one generated vendor bill is not in draft state")
        if env["account.move"].search_count([
            ("move_type", "=", "in_invoice"), ("state", "=", "posted"),
        ]) != posted_bill_count_before:
            raise RuntimeError("Posted vendor bill count changed")
        if po_line.qty_received != po_received_before or po_line.qty_invoiced != po_invoiced_before:
            raise RuntimeError("P00014 received/invoiced quantities changed; refusing to commit")
        if env["pos.order.line"].search_count([("order_id.state", "in", ["paid", "done", "invoiced"])]) != sale_line_count_before:
            raise RuntimeError("POS sales history changed")
        if env["pos.config"].search_count([("pricelist_id", "in", created_pricelists.ids)]) > 0:
            raise RuntimeError("A mock pricelist was unexpectedly assigned to a POS configuration")

        if marker_record:
            marker_record.write({"value": VERSION})
        else:
            parameters.create({"key": MARKER, "value": VERSION})
        summary.update({
            "created_lots": len(lot_output),
            "vendor_bills_created": len(created_bills),
            "vendor_bills_posted": 0,
            "promotion_rules_created": len(promotion_output),
            "fresh_on_hand_units_after": round(sum(total_before.values()), 4),
            "pos_paid_order_lines_preserved": sale_line_count_before,
            "posted_vendor_bills_preserved": posted_bill_count_before,
            "purchase_order": purchase_order.name,
            "purchase_order_qty_received_preserved": po_received_before,
            "purchase_order_qty_invoiced_preserved": po_invoiced_before,
            "mock_pricelist_assigned_to_pos": False,
        })
        if COMMIT:
            env.cr.commit()
            OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
            csv_export("applied_expiry_lots.csv", lot_output, [
                "product_code", "product_name", "product_id", "location", "lot_name", "lot_id", "quantity",
                "recent_daily_sales_30d", "received_date", "expiration_date_kst", "near_expiry_seed",
            ])
            csv_export("applied_mock_bills.csv", invoice_output, [
                "scenario_id", "document_type", "invoice_ref", "move_id", "state", "written_date", "due_date",
                "issue_status", "issued_date", "transmission_status", "transmitted_at", "vendor", "buyer",
                "vendor_partner_id", "purchase_order", "purchase_order_line_id", "product_code", "quantity",
                "unit_price_krw", "supply_amount_krw", "vat_amount_krw", "total_amount_krw", "vat_rate_percent",
                "fake_seller_registration_id", "fake_buyer_registration_id", "expected_issue",
            ])
            csv_export("applied_promotions.csv", promotion_output, [
                "campaign_id", "pricelist_name", "pricelist_id", "item_id", "product_code", "product_name",
                "discount_percent", "start_date_kst", "end_date_kst", "discount_reason", "assigned_to_pos",
            ])
            shelf_output = []
            for product in products:
                entry = policy.get(product.id)
                if entry:
                    shelf_output.append({
                        "product_code": product.default_code or "",
                        "product_name": product.display_name,
                        "product_id": product.id,
                        "pos_categories": "|".join(sorted(category.name for category in product.product_tmpl_id.pos_categ_ids)),
                        "shelf_life_days": entry["days"],
                        "tracking": entry["tracking"],
                        "rule_match": entry["rule"]["match"],
                        "source": entry["rule"]["source"],
                    })
            csv_export("applied_shelf_life.csv", shelf_output, [
                "product_code", "product_name", "product_id", "pos_categories", "shelf_life_days", "tracking", "rule_match", "source",
            ])
            (OUTPUT_DIR / "seed_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print("COMMITTED " + json.dumps(summary, ensure_ascii=False, sort_keys=True))
            print("OUTPUT_DIR " + str(OUTPUT_DIR))
        else:
            env.cr.rollback()
            summary["mode"] = "apply_preview_rolled_back"
            print("ROLLED_BACK_PREVIEW " + json.dumps(summary, ensure_ascii=False, sort_keys=True))
    except Exception:
        env.cr.rollback()
        raise


run_seed()
