import { generateMockSales, summarizeMockSales } from "./mock-sales.mjs";

const asOf = process.argv[2] ?? "2026-12-01";
const dataset = generateMockSales(asOf);
console.log(JSON.stringify(process.argv.includes("--raw") ? dataset : {
  asOf, salesRecords: dataset.sales.length, products: summarizeMockSales(dataset),
}, null, 2));
