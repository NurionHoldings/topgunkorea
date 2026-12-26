import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

const banned = ["needs_review", "type-review", "settlebank", "HECTO_", "unit-test-aes", "unit-test-hash", "pktHash", "검토 필요", "가상 예시", "importUnitCost", "domesticUnitCost"];
const files = [];

function walk(dir) {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) walk(path);
    else files.push(path);
  }
}

walk("out");
assert.equal(files.some((path) => path.replaceAll("\\", "/").endsWith("/arkaon-index.json")), false);
assert.equal(files.some((path) => path.endsWith(".map")), false);
const publicIndex = files.find((path) => path.replaceAll("\\", "/").endsWith("/arkaon-public.json"));
assert.ok(publicIndex);
const published = readFileSync(publicIndex, "utf8");
assert.equal(published.includes("imageHash"), false);
assert.equal(published.includes("productFeatures"), false);
for (const path of files) {
  if (path.endsWith(".png") || path.endsWith(".webp") || path.endsWith(".jpg") || path.endsWith(".gif") || path.endsWith(".ico")) continue;
  const text = readFileSync(path);
  const source = text.toString("utf8");
  for (const word of banned) assert.equal(source.includes(word), false, `${word} in ${path}`);
}
const admin = files.find((path) => path.replaceAll("\\", "/").includes("/admin/") && path.endsWith(".html"));
assert.ok(admin);
assert.match(readFileSync(admin, "utf8"), /관리자 화면은 공개 홈페이지에 없습니다/);
console.log("public build security checks passed");
