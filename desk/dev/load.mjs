// Lets Node run the real worker.js: pages come in as text and the font as bytes, as wrangler does it.
import { registerHooks } from "node:module";
import { readFileSync } from "node:fs";
registerHooks({ load(url, context, next) {
  if (url.endsWith(".html")) return { format: "module", shortCircuit: true, source: "export default " + JSON.stringify(readFileSync(new URL(url), "utf8")) };
  if (url.endsWith(".ttf")) return { format: "module", shortCircuit: true, source: `export default Buffer.from("${readFileSync(new URL(url)).toString("base64")}", "base64")` };
  return next(url, context);
} });
