import fs from "node:fs";
import vm from "node:vm";

const coreUrl = new URL("../../web/double_ma_core.js", import.meta.url);
const source = fs.readFileSync(coreUrl, "utf8");
const context = { console };
vm.createContext(context);
vm.runInContext(source, context);

const payload = JSON.parse(fs.readFileSync(0, "utf8"));
const result = context.DoubleMA.runBacktest(
  payload.rows,
  payload.symbol,
  payload.params,
  payload.dateRange || {},
);
process.stdout.write(JSON.stringify(result));
