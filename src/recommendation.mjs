// Input contains the two most recent complete months, newest first.
export function recommend({ months, leadDays, available, confirmedIncoming, minimum, multiple, unitCost, salePrice }) {
  if (!Array.isArray(months) || months.length !== 2 ||
      months.some(month => !month || !Number.isSafeInteger(month.days) ||
        month.days < 28 || month.days > 31 || !Number.isFinite(month.netSales) || month.netSales < 0)) {
    return { status: "REVIEW_REQUIRED", reason: "판매 이력 확인 필요" };
  }
  const numbers = [leadDays, available, confirmedIncoming, minimum, multiple, unitCost, salePrice];
  if (numbers.some(value => !Number.isFinite(value) || value < 0) ||
      !Number.isSafeInteger(minimum) || !Number.isSafeInteger(multiple) || multiple === 0) {
    return { status: "REVIEW_REQUIRED", reason: "재고·납기·단가 또는 발주 정책 확인 필요" };
  }
  const [last, previous] = months;
  const dailyDemand = 0.7 * last.netSales / last.days + 0.3 * previous.netSales / previous.days;
  const targetStock = Math.ceil(dailyDemand * (leadDays + 2));
  const required = Math.ceil(targetStock - available - confirmedIncoming);
  const quantity = required <= 0 ? 0 : Math.ceil(Math.max(required, minimum) / multiple) * multiple;
  const cost = quantity * unitCost;
  const unitMargin = salePrice - unitCost;
  const marginPercent = salePrice > 0 ? 100 * (unitMargin / salePrice) : null;
  if (!Number.isSafeInteger(targetStock) || !Number.isSafeInteger(quantity) ||
      !Number.isFinite(cost) || (marginPercent !== null && !Number.isFinite(marginPercent))) {
    return { status: "REVIEW_REQUIRED", reason: "계산 가능한 수치 범위 초과" };
  }
  return { status: quantity > 0 ? "RECOMMENDED" : "SUFFICIENT_STOCK",
    dailyDemand, targetStock, quantity, cost, unitMargin, marginPercent,
    warnings: months.some(month => month.stockoutDays > 0) ? ["품절 기간이 있어 수요가 과소 추정될 수 있습니다."] : [] };
}
