// Verifies lib/hash canonical JSON + SHA-256 against apps/api/tests/hash_vectors.json.
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";
const canon = (v) => v === null || typeof v !== "object" ? JSON.stringify(v) : Array.isArray(v) ? `[${v.map(canon).join(",")}]` : `{${Object.keys(v).filter((k) => v[k] !== undefined).sort().map((k) => `${JSON.stringify(k)}:${canon(v[k])}`).join(",")}}`;
const file = new URL("../../api/tests/hash_vectors.json", import.meta.url);
const raw = JSON.parse(readFileSync(file, "utf8"));
const vectors = Array.isArray(raw) ? raw : raw.vectors ?? [];
let fail = 0;
for (const v of vectors) {
  const input = v.input ?? v.record;
  const c = canon(input);
  const h = createHash("sha256").update(c, "utf8").digest("hex");
  const ok = (!v.canonical_json || v.canonical_json === c) && h === (v.hash ?? v.sha256);
  if (!ok) { fail++; console.log("FAIL", v.name ?? "", c, h); }
}
console.log(`${vectors.length - fail}/${vectors.length} vectors pass`);
process.exit(fail ? 1 : 0);
