import { recommend } from "./recommendation.mjs";

const catalog = {
  간편식: ["삼각김밥 참치마요", "삼각김밥 전주비빔", "불고기 도시락", "계란 샌드위치", "치킨 샐러드", "김치 주먹밥", "햄치즈 토스트", "참치 김밥"],
  음료: ["생수", "탄산수", "콜라", "사이다", "아메리카노", "바나나 우유", "오렌지 주스", "이온 음료"],
  식품: ["감자칩", "초코 과자", "컵라면", "초코 우유빵", "소금빵", "견과류", "젤리"],
  생활용품: ["물티슈", "휴대용 티슈", "칫솔", "치약", "종이컵", "건전지", "마스크"],
};

export function generateMockSales(asOf) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(asOf) || Number.isNaN(Date.parse(asOf)) ||
      new Date(asOf).toISOString().slice(0, 10) !== asOf) {
    throw new Error("기준일은 YYYY-MM-DD 형식의 유효한 날짜여야 합니다.");
  }
  const date = new Date(asOf);
  const products = Object.entries(catalog).flatMap(([category, names]) =>
    names.map(name => ({ category, name }))).map((product, index) => ({
    ...product, id: `DEMO-${String(index + 1).padStart(3, "0")}`,
    leadDays: 1 + index % 3, available: 5 + index % 23, confirmedIncoming: 0,
    minimum: 6, multiple: 6, unitCost: index === 0 ? 950 : 700 + index * 50,
    salePrice: 1500 + index * 100,
  }));
  const sales = [];
  for (let offset = 1; offset <= 3; offset++) {
    const end = new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth() - offset + 1, 0));
    const month = end.toISOString().slice(0, 7);
    for (const [index, product] of products.entries()) {
      for (let day = 1; day <= end.getUTCDate(); day++) {
        const soldOn = `${month}-${String(day).padStart(2, "0")}`;
        const weekend = [0, 6].includes(new Date(soldOn).getUTCDay());
        const baseline = 2 + index % 8 + (index * 7 + day * 3 + offset) % 5 + (weekend ? 3 : 0);
        const scenario = offset === 1 && index === 0 && day === 12 ? "SURGE"
          : offset === 1 && index === 1 && day === 13 ? "STOCKOUT"
          : offset === 1 && index === 2 && day === 14 ? "DROP" : null;
        const canceled = scenario === null && (day + index) % 23 === 0;
        const quantity = scenario === "SURGE" ? baseline * 4 : scenario === "STOCKOUT" ? 0
          : scenario === "DROP" ? 1 : baseline;
        sales.push({ id: `${product.id}/${soldOn}`, productId: product.id, soldOn,
          status: canceled ? "CANCELED" : "DONE", quantity,
          returns: !canceled && scenario === null && (day + index) % 11 === 0 ? 1 : 0, scenario });
      }
    }
  }
  return { asOf, products, sales };
}

export function summarizeMockSales(dataset) {
  const monthly = new Map();
  for (const sale of dataset.sales) {
    const month = sale.soldOn.slice(0, 7);
    const key = `${sale.productId}/${month}`;
    const summary = monthly.get(key) ?? { month, days: new Date(Date.UTC(
      Number(month.slice(0, 4)), Number(month.slice(5)), 0)).getUTCDate(), netSales: 0, stockoutDays: 0 };
    if (sale.status === "DONE") summary.netSales += sale.quantity - sale.returns;
    if (sale.scenario === "STOCKOUT") summary.stockoutDays++;
    monthly.set(key, summary);
  }
  return dataset.products.map(product => {
    const months = [...monthly.entries()].filter(([key]) => key.startsWith(`${product.id}/`))
      .map(([, summary]) => summary).sort((a, b) => b.month.localeCompare(a.month));
    return { id: product.id, name: product.name, months,
      recommendation: recommend({ ...product, months: months.slice(0, 2) }) };
  });
}
