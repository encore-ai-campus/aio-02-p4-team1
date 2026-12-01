import { readFileSync, writeFileSync } from "node:fs";

const source = file => readFileSync(new URL(file, import.meta.url), "utf8");
const rules = source("../src/recommendation.mjs").replace("export function", "function");
const aggregation = source("../src/mock-sales.mjs").split("export function summarizeMockSales")[1];
const nodes = [
  { id: "start", name: "수동 실행", type: "n8n-nodes-base.manualTrigger", typeVersion: 1, position: [0, 0], parameters: {} },
  { id: "read", name: "Odoo 판매 이력 조회", type: "n8n-nodes-base.httpRequest", typeVersion: 4.2,
    position: [260, 0], parameters: {
      url: "http://erp-ai-odoo-web-1:8069/erpilot/live-inventory",
      authentication: "genericCredentialType", genericAuthType: "httpHeaderAuth",
      sendHeaders: true, headerParameters: { parameters: [{ name: "X-Odoo-Database", value: "convenience_demo" }] },
      options: { timeout: 10000 },
    } },
  { id: "calculate", name: "월별 집계와 발주 추천", type: "n8n-nodes-base.code", typeVersion: 2,
    position: [520, 0], parameters: {
      jsCode: rules + "\nfunction summarizeMockSales" + aggregation +
        `\nconst snapshot = $input.first().json;
const products = new Map(snapshot.products.map(item => [item.id, item]));
return summarizeMockSales(snapshot).map(row => {
  const { available, confirmedIncoming, odooProductId, approvalToken, reviewReason } = products.get(row.id);
  const missing = snapshot.months.slice(0, 2).some((month, index) => row.months[index]?.month !== month);
  const reason = reviewReason || (missing ? "최근 2개월 POS 이력 확인 필요" : null);
  const recommendation = reason ? { status: "REVIEW_REQUIRED", reason } : row.recommendation;
  return { json: { ...row, recommendation, available, confirmedIncoming, odooProductId, salesSource: snapshot.salesSource,
    ...(recommendation.status === "RECOMMENDED" ? { approvalToken } : {}) } };
});`,
    } },
];
const workflow = { name: "ERPilot - Odoo 판매 기반 발주 추천", nodes, active: false,
  settings: { executionOrder: "v1" },
  connections: Object.fromEntries(nodes.slice(0, -1).map((node, index) =>
    [node.name, { main: [[{ node: nodes[index + 1].name, type: "main", index: 0 }]] }])) };
const discordNodes = [
  { id: "summary", name: "승인 요청 요약", type: "n8n-nodes-base.code", typeVersion: 2,
    position: [780, 0], parameters: { jsCode: `
const rows = $input.all().map(item => item.json).filter(row => row.recommendation.status === "RECOMMENDED");
if (!rows.length) return [];
const total = rows.reduce((sum, row) => sum + row.recommendation.cost, 0);
const lines = rows.map(row => "- " + row.name + " · " + row.recommendation.quantity + "개 · ₩" + row.recommendation.cost.toLocaleString("ko-KR"));
return [{ json: { content: ["**ERPilot 발주 추천 · 담당자 승인 대기**", ...lines,
  "합계 ₩" + total.toLocaleString("ko-KR"), "승인 후 Odoo 발주 초안을 생성합니다."].join("\\n") } }];` } },
  { id: "notify", name: "Discord 승인 요청 알림", type: "n8n-nodes-base.discord", typeVersion: 2,
    position: [1040, 0], parameters: { authentication: "webhook", resource: "webhook",
      operation: "sendLegacy", content: "={{ $json.content }}", options: { wait: true } } },
];
const notificationNodes = [...nodes, ...discordNodes];
const notificationWorkflow = { ...workflow, name: "ERPilot - POS 추천 및 Discord 알림",
  nodes: notificationNodes, connections: Object.fromEntries(notificationNodes.slice(0, -1).map((node, index) =>
    [node.name, { main: [[{ node: notificationNodes[index + 1].name, type: "main", index: 0 }]] }])) };
writeFileSync(new URL("../workflows/odoo-discord-recommendation.json", import.meta.url), JSON.stringify(notificationWorkflow, null, 2) + "\n");
writeFileSync(new URL("../workflows/odoo-recommendation.json", import.meta.url), JSON.stringify(workflow, null, 2) + "\n");

const approvalNodes = [
  nodes[0],
  { id: "decision", name: "담당자 승인 입력", type: "n8n-nodes-base.code", typeVersion: 2,
    position: [260, 0], parameters: { jsCode: `// 승인할 행의 approvalToken과 quantity를 배열에 넣고 APPROVE를 입력하세요.
const decision = "";
const approvedRows = [];
if (decision !== "APPROVE" || !approvedRows.length || approvedRows.some(({ approvalToken, quantity }) =>
  !approvalToken || !Number.isSafeInteger(quantity) || quantity <= 0)) {
  throw new Error("담당자 승인, 추천 토큰 및 수량이 필요합니다.");
}
return approvedRows.map(({ approvalToken, quantity }) => ({ json: { decision, approvalToken, quantity } }));` } },
  { ...nodes[1], id: "draft", name: "Odoo 발주 초안 생성", position: [520, 0], parameters: {
    ...nodes[1].parameters, method: "POST",
    url: "http://erp-ai-odoo-web-1:8069/erpilot/approved-draft",
    sendBody: true, specifyBody: "json", jsonBody: "={{ JSON.stringify($json) }}",
  } },
];
const approvalWorkflow = { ...workflow, name: "ERPilot - 담당자 승인 후 Odoo 발주 초안",
  nodes: approvalNodes, connections: Object.fromEntries(approvalNodes.slice(0, -1).map((node, index) =>
    [node.name, { main: [[{ node: approvalNodes[index + 1].name, type: "main", index: 0 }]] }])) };
writeFileSync(new URL("../workflows/odoo-approval.json", import.meta.url), JSON.stringify(approvalWorkflow, null, 2) + "\n");
