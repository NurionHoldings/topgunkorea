import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { VISION, toCandidate } from "../lib/arkaon-score.mjs";
import { describeImage } from "./image-features.mjs";

const root = fileURLToPath(new URL("..", import.meta.url));
const catalog = JSON.parse(readFileSync(new URL("../data/catalog.json", import.meta.url), "utf8"));

async function described(relativePath) {
  if (!relativePath) return null;
  return describeImage(join(root, "public", relativePath.replace(/^\//, "")));
}

const index = [];
for (const product of catalog.products) {
  const candidate = toCandidate(product);
  const views = [];
  for (const image of (product.images || []).slice(0, 3)) {
    const describedImage = await described(image.list || null);
    if (describedImage) views.push(describedImage);
  }
  candidate.imageHash = views[0]?.imageHash || null;
  candidate.productFeatures = views.map(({ silhouette, color, pattern }) => ({ silhouette, color, pattern }));
  candidate.supplyPath = "unspecified";
  index.push(candidate);
}
writeFileSync(new URL("../public/arkaon-index.json", import.meta.url), JSON.stringify({ vision: VISION, products: index }));
