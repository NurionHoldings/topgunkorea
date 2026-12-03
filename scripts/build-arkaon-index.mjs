import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import sharp from "sharp";
import { VISION, toCandidate } from "../lib/arkaon-score.mjs";

const root = fileURLToPath(new URL("..", import.meta.url));
const catalog = JSON.parse(readFileSync(new URL("../data/catalog.json", import.meta.url), "utf8"));

async function designHash(relativePath) {
  if (!relativePath) return null;
  const file = join(root, "public", relativePath.replace(/^\//, ""));
  const { data } = await sharp(file).resize(9, 8, { fit: "cover", position: "centre" }).grayscale().raw().toBuffer({ resolveWithObject: true });
  let bits = "";
  for (let y = 0; y < 8; y += 1) {
    for (let x = 0; x < 8; x += 1) bits += data[y * 9 + x] < data[y * 9 + x + 1] ? "1" : "0";
  }
  return bits;
}

const index = [];
for (const product of catalog.products) {
  const candidate = toCandidate(product);
  candidate.imageHash = await designHash(product.images?.[0]?.list || null);
  candidate.supplyPath = "unspecified";
  index.push(candidate);
}
writeFileSync(new URL("../public/arkaon-index.json", import.meta.url), JSON.stringify({ vision: VISION, products: index }));
