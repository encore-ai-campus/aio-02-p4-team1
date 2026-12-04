#!/usr/bin/env python3
"""Generate reproducible, weekday-aware mock POS sales from an Odoo snapshot."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import re
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path


HERE = Path(__file__).resolve().parent
KST = timezone(timedelta(hours=9))
WEEKDAY_KEYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
WEEKDAY_NAMES_KO = ("월", "화", "수", "목", "금", "토", "일")


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="raise")
        writer.writeheader()
        writer.writerows(rows)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def poisson(rng: random.Random, lam: float) -> int:
    """Knuth's exact Poisson sampler; the expected monthly volume is modest."""
    if lam <= 0:
        return 0
    threshold = math.exp(-lam)
    product = 1.0
    count = 0
    while product > threshold:
        count += 1
        product *= rng.random()
    return count - 1


def parse_price(value: str) -> int:
    amount = Decimal(value).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    if amount <= 0:
        raise ValueError(f"가격은 양수여야 합니다: {value}")
    return int(amount)


def get_dates(start: date, end: date) -> list[date]:
    result: list[date] = []
    current = start
    while current <= end:
        result.append(current)
        current += timedelta(days=1)
    return result


def report_profile(category, name):
    if category == "주류":
        return "alcohol"
    if category in ("식료", "과자/스낵류", "냉장") and re.search("안주|육포|먹태|황태채|건오징어|찜오징어|실오징어|촉촉오징어|오징어다리|불닭오징어|오징어땅콩", name):
        return "alcohol"
    if category == "Fresh Food":
        return "meal"
    if category == "과자/스낵류":
        return "snack"
    if category == "담배":
        return "tobacco"
    if category == "신문/잡지":
        return "morning"
    if category in ("냉장", "음료"):
        return "drink"
    return "general"


def assign_report_times(rows, criteria):
    """Keep line quantities intact so even per-line VAT rounding stays identical."""
    seed = criteria["random_seed"]
    profiles = criteria["report_hour_weights_kst"]
    weights = {}
    used = {}
    stamps = {}
    rng = random.Random(f"{seed}:report-hours")
    for row in rows:
        day = row["sale_datetime_kst"][:10]
        code = row["product_code"]
        if code not in weights:
            profile = report_profile(row["category"], row["product_name"])
            sku_rng = random.Random(f"{seed}:{code}")
            weights[code] = [w * sku_rng.uniform(0.8, 1.2) for w in profiles[profile]]
        taken = used.setdefault((day, code), set())
        hours = [h for h in range(24) if h not in taken]
        hour = rng.choices(hours, weights=[weights[code][h // 2] for h in hours])[0]
        taken.add(hour)
        if (day, hour) not in stamps:
            stamps[day, hour] = f"{day}T{hour:02}:{rng.randrange(60):02}:{rng.randrange(60):02}+09:00"
        row["sale_datetime_kst"] = stamps[day, hour]
        row["order_id"] = f"SIMPOS-{day.replace('-', '')}-{hour:02}"
    rows.sort(key=lambda row: (row["sale_datetime_kst"], row["product_code"]))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("criteria", nargs="?", type=Path, default=HERE / "generation_criteria.json")
    criteria_path = parser.parse_args().criteria.resolve()
    output_dir = criteria_path.parent
    criteria = json.loads(criteria_path.read_text(encoding="utf-8"))
    source_path = output_dir / criteria["source_products_file"]
    weight_path = output_dir / criteria["weekday_weights_file"]
    source = read_csv(source_path)
    rules = read_csv(weight_path)

    baseline = criteria.get("baseline", criteria["existing_history"]["all_completed_pos"])
    baseline_days = baseline["calendar_days"]
    baseline_qty = None
    if "baseline" in criteria:
        baseline_qty = {
            row["product_code"]: float(row["historical_net_qty"])
            for row in read_csv(output_dir / baseline["file"])
        }
    period = criteria["period_kst"]
    start = date.fromisoformat(period["start_date"])
    end = date.fromisoformat(period["end_date"])
    dates = get_dates(start, end)
    if "recommendation_date_kst" in period:
        reference = date.fromisoformat(period["recommendation_date_kst"])
        if end != reference - timedelta(days=1) or date.fromisoformat(baseline["end_date_kst"]) >= start:
            raise ValueError("The sales period must end before the recommendation date and follow the baseline.")
    if len(dates) != period["calendar_days"]:
        raise ValueError("기간의 날짜 수와 기준 파일이 일치하지 않습니다.")

    if not source:
        raise ValueError("상품 스냅샷이 비어 있습니다.")
    source_by_code: dict[str, dict[str, str]] = {}
    for product in source:
        code = product["product_code"].strip()
        if not code or code in source_by_code:
            raise ValueError(f"상품 코드가 비어 있거나 중복입니다: {code!r}")
        if not product["product_name"].strip():
            raise ValueError(f"상품명이 비어 있습니다: {code}")
        if int(product["pos_category_count"]) != 1:
            raise ValueError(f"POS 카테고리가 정확히 하나가 아닙니다: {code}")
        if Decimal(product["historical_net_qty"]) < 0:
            raise ValueError(f"기간 순판매량이 음수입니다: {code}")
        source_by_code[code] = product

    groups: dict[str, dict[str, object]] = {}
    categories = {p["pos_categories"].strip() for p in source}
    for rule in rules:
        pattern_text = rule["product_name_regex"].strip()
        rule["_pattern"] = re.compile(pattern_text) if pattern_text else None
        groups[rule["demand_group"]] = rule
    for category in categories:
        if not any(rule["pos_category"] == category for rule in rules):
            raise ValueError(f"요일 가중치 규칙이 없는 POS 카테고리: {category}")

    product_data: list[dict[str, object]] = []
    for product in sorted(source, key=lambda item: item["product_code"]):
        matches = [
            rule for rule in rules
            if rule["pos_category"] == product["pos_categories"].strip()
            and (rule["_pattern"] is None or rule["_pattern"].search(product["product_name"]))
        ]
        if not matches:
            raise ValueError(f"수요 그룹을 정할 수 없습니다: {product['product_code']}")
        rule = max(matches, key=lambda item: int(item["priority"]))
        historical_qty = (
            baseline_qty.get(product["product_code"], 0.0)
            if baseline_qty is not None else float(product["historical_net_qty"])
        )
        group = rule["demand_group"]
        product_data.append({
            "code": product["product_code"].strip(),
            "name": product["product_name"].strip(),
            "category": product["pos_categories"].strip(),
            "group": group,
            "price": parse_price(product["current_list_price_krw"]),
            "base_lambda": max(0.0, historical_qty / baseline_days),
        })

    if len(product_data) != len(source_by_code):
        raise ValueError("상품 코드 기준 상품 수가 일치하지 않습니다.")

    # Normalize each demand group's raw weekday weights over the actual dates in this month.
    normalized_weights: dict[str, dict[int, float]] = {}
    expected_weekday_index: dict[tuple[str, int], float] = {}
    for group, rule in groups.items():
        raw_by_weekday = {i: float(rule[WEEKDAY_KEYS[i]]) for i in range(7)}
        month_mean = sum(raw_by_weekday[d.weekday()] for d in dates) / len(dates)
        if month_mean <= 0:
            raise ValueError(f"요일 가중치 평균이 0 이하입니다: {group}")
        normalized_weights[group] = {i: value / month_mean for i, value in raw_by_weekday.items()}
        for i in range(7):
            matching_dates = [d for d in dates if d.weekday() == i]
            expected_weekday_index[(group, i)] = (
                sum(normalized_weights[group][d.weekday()] for d in matching_dates) / len(matching_dates)
                if matching_dates else 0.0
            )

    rng = random.Random(int(criteria["random_seed"]))
    week_numbers = {d: (d - start).days // 7 + 1 for d in dates}
    sku_multiplier = {p["code"]: rng.uniform(*criteria["sales_model"]["sku_level_multiplier_uniform"]) for p in product_data}
    week_multiplier = {
        (p["code"], week): rng.uniform(*criteria["sales_model"]["week_of_month_multiplier_uniform"])
        for p in product_data for week in sorted(set(week_numbers.values()))
    }
    hour_profiles = criteria["hour_profiles_kst"]
    hourly_quantities: Counter[tuple[date, int, str]] = Counter()
    daily_quantities: Counter[tuple[date, str]] = Counter()

    for product in product_data:
        group = str(product["group"])
        profile = hour_profiles[groups[group]["hour_profile"]]
        hours = [int(hour) for hour in profile["hours"]]
        hour_weights = [float(weight) for weight in profile["weights"]]
        for day in dates:
            lam = (
                float(product["base_lambda"])
                * sku_multiplier[str(product["code"])]
                * normalized_weights[group][day.weekday()]
                * week_multiplier[(str(product["code"]), week_numbers[day])]
            )
            quantity = poisson(rng, lam)
            daily_quantities[(day, str(product["code"]))] = quantity
            if quantity:
                allocated_hours = rng.choices(hours, weights=hour_weights, k=quantity)
                for hour in allocated_hours:
                    hourly_quantities[(day, hour, str(product["code"]))] += 1

    # One deterministic KST timestamp per synthetic date-hour order bucket.
    bucket_keys = sorted({(day, hour) for day, hour, _ in hourly_quantities})
    bucket_timestamps: dict[tuple[date, int], str] = {}
    for day, hour in bucket_keys:
        minute = rng.randrange(60)
        second = rng.randrange(60)
        bucket_timestamps[(day, hour)] = datetime.combine(day, time(hour, minute, second), tzinfo=KST).isoformat(timespec="seconds")

    raw_rows: list[dict[str, object]] = []
    product_by_code = {str(p["code"]): p for p in product_data}
    for (day, hour, code), quantity in sorted(hourly_quantities.items()):
        product = product_by_code[code]
        order_id = f"SIMPOS-{day:%Y%m%d}-{hour:02d}"
        price = int(product["price"])
        gross = quantity * price
        supply = (gross * 100 + 55) // 110
        raw_rows.append({
            "sale_datetime_kst": bucket_timestamps[(day, hour)],
            "order_id": order_id,
            "product_code": code,
            "product_name": product["name"],
            "category": product["category"],
            "sale_quantity": quantity,
            "unit_price_krw": price,
            "sale_amount_krw": gross,
            "supply_amount_krw": supply, "vat_rate_percent": 10,
            "vat_amount_krw": gross - supply, "sale_amount_incl_vat_krw": gross,
        })

    assign_report_times(raw_rows, criteria)

    daily_rows: list[dict[str, object]] = []
    for product in product_data:
        for day in dates:
            daily_rows.append({
                "sale_date_kst": day.isoformat(),
                "product_code": product["code"],
                "product_name": product["name"],
                "category": product["category"],
                "net_sales_quantity": daily_quantities[(day, str(product["code"]))],
            })

    write_csv(output_dir / criteria["outputs"]["raw_csv"], [
        "sale_datetime_kst", "order_id", "product_code", "product_name", "category",
        "sale_quantity", "unit_price_krw", "sale_amount_krw",
        "supply_amount_krw", "vat_rate_percent", "vat_amount_krw", "sale_amount_incl_vat_krw",
    ], raw_rows)
    write_csv(output_dir / criteria["outputs"]["daily_csv"], [
        "sale_date_kst", "product_code", "product_name", "category", "net_sales_quantity",
    ], daily_rows)

    # Compare the configured index and realized monthly per-SKU daily average by weekday.
    sku_count_by_group = Counter(str(p["group"]) for p in product_data)
    category_rows: list[dict[str, object]] = []
    observed_indices: dict[tuple[str, int], float] = {}
    for group in sorted(groups):
        group_products = [p for p in product_data if p["group"] == group]
        group_total = sum(daily_quantities[(day, str(p["code"]))] for p in group_products for day in dates)
        overall_avg_per_sku_day = group_total / (len(group_products) * len(dates)) if group_products else 0.0
        for weekday in range(7):
            weekdays_dates = [d for d in dates if d.weekday() == weekday]
            total = sum(daily_quantities[(day, str(p["code"]))] for p in group_products for day in weekdays_dates)
            observed_avg = total / (len(group_products) * len(weekdays_dates)) if group_products and weekdays_dates else 0.0
            observed_index = observed_avg / overall_avg_per_sku_day if overall_avg_per_sku_day else 0.0
            observed_indices[(group, weekday)] = observed_index
            category_rows.append({
                "demand_group": group,
                "pos_category": groups[group]["pos_category"],
                "weekday": WEEKDAY_NAMES_KO[weekday],
                "dates_in_month": len(weekdays_dates),
                "product_count": sku_count_by_group[group],
                "net_sales_quantity": total,
                "avg_qty_per_product_day": round(observed_avg, 4),
                "expected_weight_index": round(expected_weekday_index[(group, weekday)], 4),
                "observed_sales_index": round(observed_index, 4),
            })
    write_csv(output_dir / criteria["outputs"]["weekday_validation_csv"], [
        "demand_group", "pos_category", "weekday", "dates_in_month", "product_count",
        "net_sales_quantity", "avg_qty_per_product_day", "expected_weight_index", "observed_sales_index",
    ], category_rows)

    # Validate keys, exact catalog identity, sums, zero days, and amounts.
    raw_line_keys: set[tuple[str, str]] = set()
    raw_total_qty = 0
    raw_total_amount = 0
    for row in raw_rows:
        code = str(row["product_code"])
        if code not in source_by_code:
            raise ValueError(f"원본에 없는 상품 코드: {code}")
        expected = source_by_code[code]
        if (row["product_name"], row["category"]) != (expected["product_name"], expected["pos_categories"]):
            raise ValueError(f"상품 코드·상품명·카테고리 매칭 오류: {code}")
        key = (str(row["order_id"]), code)
        if key in raw_line_keys:
            raise ValueError(f"중복 주문 상품 행: {key}")
        raw_line_keys.add(key)
        if int(row["sale_quantity"]) <= 0:
            raise ValueError(f"원본 판매 수량은 양수여야 합니다: {key}")
        if int(row["sale_amount_krw"]) != int(row["sale_quantity"]) * int(row["unit_price_krw"]):
            raise ValueError(f"금액 검증 오류: {key}")
        raw_total_qty += int(row["sale_quantity"])
        raw_total_amount += int(row["sale_amount_krw"])

    daily_total_qty = sum(int(row["net_sales_quantity"]) for row in daily_rows)
    daily_key_count = len({(str(row["sale_date_kst"]), str(row["product_code"])) for row in daily_rows})
    expected_daily_rows = len(product_data) * len(dates)
    if len(daily_rows) != expected_daily_rows or daily_key_count != expected_daily_rows:
        raise ValueError("일일 집계가 상품×날짜 전체 조합을 포함하지 않습니다.")
    if raw_total_qty != daily_total_qty:
        raise ValueError(f"원본·집계 수량 합계 불일치: {raw_total_qty} != {daily_total_qty}")
    if any(not (start <= datetime.fromisoformat(str(row["sale_datetime_kst"])).date() <= end) for row in raw_rows):
        raise ValueError("판매 일시가 선택 기간 밖에 있습니다.")
    if len(raw_line_keys) != len(raw_rows):
        raise ValueError("원본 거래 키가 중복됩니다.")

    # Main pattern checks are reported as evidence, without forcing stochastic samples to an exact target.
    def mean_index(group: str, weekdays: tuple[int, ...]) -> float:
        return sum(observed_indices[(group, day)] for day in weekdays) / len(weekdays)

    pattern_checks = []
    main_groups = [group for group in ("신선식품-도시락김밥", "주류", "과자류-주말안주") if group in groups]
    for group in main_groups:
        if group == "신선식품-도시락김밥":
            weekdays_avg = mean_index(group, (0, 1, 2, 3, 4))
            weekend_avg = mean_index(group, (5, 6))
            relation = "평일>주말"
            passed = weekdays_avg > weekend_avg
            pattern_checks.append((group, relation, weekdays_avg, weekend_avg, passed))
        else:
            fri_sat_avg = mean_index(group, (4, 5))
            mon_thu_avg = mean_index(group, (0, 1, 2, 3))
            relation = "금·토>월~목"
            passed = fri_sat_avg > mon_thu_avg
            pattern_checks.append((group, relation, fri_sat_avg, mon_thu_avg, passed))

    raw_path = output_dir / criteria["outputs"]["raw_csv"]
    daily_path = output_dir / criteria["outputs"]["daily_csv"]
    weekday_path = output_dir / criteria["outputs"]["weekday_validation_csv"]
    summary_path = output_dir / criteria["outputs"]["summary_markdown"]
    zero_days = sum(1 for row in daily_rows if int(row["net_sales_quantity"]) == 0)
    distinct_orders = len({str(row["order_id"]) for row in raw_rows})
    raw_digest, daily_digest, weekday_digest = sha256(raw_path), sha256(daily_path), sha256(weekday_path)

    command = f"python {Path('data/mock_pos_sales') / HERE.name / 'generate_mock_pos_sales.py'}"
    if output_dir != HERE:
        command += f" data/mock_pos_sales/{output_dir.name}/{criteria_path.name}"
    command = command.replace(chr(92), "/")
    lines = [
        f"# {start.isoformat()} ~ {end.isoformat()} 모의 POS 판매 생성 기준 및 검증 요약",
        "",
        "## 기준 데이터와 기간",
        "",
        f"- 기준 DB: Odoo `{criteria['source_database']}` 읽기 전용 상품·판매 스냅샷 ({criteria['source_snapshot_date_kst']} KST)",
        f"- 현재 POS 상품: {len(product_data):,}종. 상품 코드·상품명·POS 카테고리는 입력 스냅샷 값을 그대로 사용했습니다.",
        f"- 기존 완료 POS 이력: {criteria['existing_history']['all_completed_pos']['start_date_kst']}~{criteria['existing_history']['all_completed_pos']['end_date_kst']} KST, {criteria['existing_history']['all_completed_pos']['orders']:,}건 주문, {criteria['existing_history']['all_completed_pos']['lines']:,}개 판매 행, 순판매 {criteria['existing_history']['all_completed_pos']['net_sales_qty']:,}개.",
        f"- 생성 기간: **{start.isoformat()}~{end.isoformat()} KST** ({len(dates)}일). {period['rationale']}",
        f"- 난수 시드: `{criteria['random_seed']}`. 같은 입력 파일과 Python 표준 라이브러리로 재생성할 수 있습니다.",
        "",
        "## 생성 가정",
        "",
        f"- 상품별 기본 일 판매량은 {baseline['start_date_kst']}~{baseline['end_date_kst']}의 순판매량÷{baseline_days}일로 잡고, 상품별 고정 배수와 주차 배수를 시드로 추출했습니다.",
        "- 일 판매량은 포아송 분포로 생성하고, 해당 상품 카테고리·이름으로 정한 수요 그룹의 월~일 가중치를 적용했습니다. 선택한 기간의 날짜 수 기준으로 그룹별 요일 가중치 평균을 1로 정규화했습니다.",
        "- 도시락·김밥 그룹은 평일 수요 우세, 주류·안주 그룹은 금·토 수요 우세 등 그룹별로 다른 가정을 사용했습니다. 규칙과 전체 수치는 `weekday_weights.csv`에 있습니다.",
        "- 반복되는 요일 패턴 위에 SKU별 주차 변동과 포아송 무판매일이 함께 반영됩니다. 공휴일 별도 효과나 계절 효과는 추가하지 않았습니다.",
        "- 현 Odoo 상품 마스터의 `list_price`를 원 단위 반올림한 단가로 사용했습니다. 가격 이력이나 행사 가격은 새로 가정하지 않았습니다.",
        "- 반품 행은 만들지 않았습니다. 그러므로 신규 자료에서 순판매량은 판매 수량과 같으며, 원거래 연결이 필요한 반품은 없습니다.",
        "- 주문 ID는 실제 영수증이 아니라 날짜×시간 버킷의 합산 모의 주문입니다. 판매 일시는 KST `+09:00` 오프셋이 포함됩니다.",
        "",
        "## 산출 및 검증",
        "",
        f"- 원본: `{raw_path.name}` — {len(raw_rows):,}개 상품 행, {distinct_orders:,}개 합산 모의 주문, 판매 수량 {raw_total_qty:,}개, 매출 합계 ₩{raw_total_amount:,}.",
        f"- 일 집계: `{daily_path.name}` — {len(daily_rows):,}행(상품 {len(product_data)}종×{len(dates)}일), 무판매 0 표시 {zero_days:,}행.",
        f"- 요일 검증: `{weekday_path.name}` — 수요 그룹별 예상 지수와 실제 상품당 일평균 판매 지수를 요일별로 비교했습니다.",
        f"- 검증 통과: 모든 원본 행의 상품 코드·이름·카테고리 매칭 확인(기준 상품 {len(source_by_code):,}종), 중복 주문ID×상품 코드 행 없음, 원본·집계 수량 합계 일치({raw_total_qty:,}), 판매금액=수량×단가, 기간 범위 정상.",
        "- 반품 수량: 0. 모든 원본 수량은 양수이며, 집계는 날짜별 순판매량입니다.",
        "",
        "### 핵심 요일 패턴 확인",
        "",
        "| 수요 그룹 | 비교 | 첫 구간 지수 | 비교 구간 지수 | 결과 |",
        "|---|---:|---:|---:|---|",
    ]
    for group, relation, first, second, passed in pattern_checks:
        lines.append(f"| {group} | {relation} | {first:.3f} | {second:.3f} | {'확인' if passed else '주의: 표본 결과가 가정 방향과 다름'} |")
    if "과자류-주말안주" in sku_count_by_group and sku_count_by_group["과자류-주말안주"] <= 5:
        lines.extend([
            "",
            f"주말안주 그룹은 현재 상품명 규칙에 일치한 상품이 {sku_count_by_group['과자류-주말안주']}종뿐입니다. 이 그룹의 요일 비교는 데모용 가정을 보여주는 값이며, 실제 매장 수요 통계로 해석하면 안 됩니다.",
        ])
    lines.extend([
        "",
        "### 재생성 파일 지문",
        "",
        f"- 원본 CSV SHA-256: `{raw_digest}`",
        f"- 일 집계 CSV SHA-256: `{daily_digest}`",
        f"- 요일 검증 CSV SHA-256: `{weekday_digest}`",
        "",
        "## 재생성 명령",
        "",
        "```powershell",
        command,
        "```",
        "",
        "이번 작업은 파일 생성과 검증까지이며 Odoo 적재, POS 이력 변경, 발주 추천 연동은 수행하지 않았습니다.",
    ])
    summary_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    failed = [check for check in pattern_checks if not check[-1]]
    print(json.dumps({
        "products": len(product_data),
        "period_kst": [start.isoformat(), end.isoformat()],
        "raw_lines": len(raw_rows),
        "mock_order_buckets": distinct_orders,
        "daily_rows": len(daily_rows),
        "zero_days": zero_days,
        "net_sales_quantity": raw_total_qty,
        "revenue_krw": raw_total_amount,
        "all_validations_passed": not failed,
        "pattern_checks": [
            {"group": g, "comparison": rel, "first_index": round(a, 4), "comparison_index": round(b, 4), "passed": ok}
            for g, rel, a, b, ok in pattern_checks
        ],
        "sha256": {"raw": raw_digest, "daily": daily_digest, "weekday": weekday_digest},
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
