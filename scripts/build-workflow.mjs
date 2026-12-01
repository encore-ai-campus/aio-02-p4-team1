import { readFileSync, writeFileSync } from "node:fs";

const source = file => readFileSync(new URL(file, import.meta.url), "utf8");
const rules = source("../src/recommendation.mjs").replace("export function", "function");
const aggregation = source("../src/mock-sales.mjs").split("export function summarizeMockSales")[1];
const nodes = [
  { id: "start", name: "수동 실행", type: "n8n-nodes-base.manualTrigger", typeVersion: 1, position: [0, 0], parameters: {} },
  { id: "read", name: "Odoo 판매 이력 조회", type: "n8n-nodes-base.httpRequest", typeVersion: 4.2,
    position: [260, 0], parameters: {
      url: "http://erp-ai-odoo-web-1:8069/erpilot/sales-snapshot",
      authentication: "genericCredentialType", genericAuthType: "httpHeaderAuth",
      sendHeaders: true, headerParameters: { parameters: [{ name: "X-Odoo-Database", value: "convenience_demo" }] },
      options: { timeout: 10000 },
    } },
  { id: "calculate", name: "월별 집계와 발주 추천", type: "n8n-nodes-base.code", typeVersion: 2,
    position: [520, 0], parameters: {
      jsCode: rules + "\nfunction summarizeMockSales" + aggregation +
        "\nconst snapshot = $input.first().json;\nreturn summarizeMockSales(snapshot).map(row => ({json: row}));",
    } },
];
const workflow = { name: "ERPilot - Odoo 판매 기반 발주 추천", nodes, active: false,
  settings: { executionOrder: "v1" },
  connections: Object.fromEntries(nodes.slice(0, -1).map((node, index) =>
    [node.name, { main: [[{ node: nodes[index + 1].name, type: "main", index: 0 }]] }])) };
writeFileSync(new URL("../workflows/odoo-recommendation.json", import.meta.url), JSON.stringify(workflow, null, 2) + "\n");
