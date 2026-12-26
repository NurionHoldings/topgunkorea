import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { VISION, imageSimilarity, toCandidate } from "../lib/arkaon-score.mjs";
import { bestProductSimilarity } from "../lib/vision-features.mjs";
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
const scores = {};
for (let left = 0; left < index.length; left += 1) {
  for (let right = left + 1; right < index.length; right += 1) {
    const image = imageSimilarity(index[left].imageHash, index[right].imageHash);
    if (image === null || image < VISION.threshold) continue;
    const form = bestProductSimilarity(index[left].productFeatures, index[right].productFeatures);
    scores[index[left].handle] = scores[index[left].handle] || {};
    scores[index[left].handle][index[right].handle] = { image, form };
  }
}
const products = index.map(({ imageHash, productFeatures, supplyPath, ...item }) => item);
mkdirSync(new URL("../state/", import.meta.url), { recursive: true });
writeFileSync(new URL("../state/arkaon-index.json", import.meta.url), JSON.stringify({ vision: VISION, products: index }));
writeFileSync(new URL("../public/arkaon-public.json", import.meta.url), JSON.stringify({
  vision: {
    method: VISION.method,
    threshold: VISION.threshold,
    limit: VISION.limit,
    identityConfirmed: false,
    designRightsConfirmed: false,
    basis: VISION.basis,
  },
  products,
  scores,
}));
rmSync(new URL("../public/arkaon-index.json", import.meta.url), { force: true });
