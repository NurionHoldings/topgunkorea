import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { MODEL_REVIEW, bestProductSimilarity, bitSimilarity } from "../lib/vision-features.mjs";
import { describeImage } from "./image-features.mjs";

const root = fileURLToPath(new URL("..", import.meta.url));
const catalog = JSON.parse(readFileSync(new URL("../data/catalog.json", import.meta.url), "utf8"));
const products = catalog.products.filter((product) => product.imageStatus === "ready" && product.images?.length);
const cache = new Map();

async function featuresFor(relativePath) {
  if (!relativePath) return null;
  if (cache.has(relativePath)) return cache.get(relativePath);
  const features = await describeImage(join(root, "public", relativePath.replace(/^\//, "")));
  cache.set(relativePath, features);
  return features;
}

const garment = /\b(bombers?|jackets?|coats?|parkas?|hoodies?|sweatshirts?|shirts?|pants|shorts)\b/i;
const otherGoods = /\b(hat|cap|beanie|mug|sunglass|keychain|bottle|backpack|luggage)\b/i;
const garments = products.filter((product) => garment.test(`${product.productType || ""} ${product.title}`) && !otherGoods.test(`${product.productType || ""} ${product.title}`));
const others = products.filter((product) => otherGoods.test(`${product.productType || ""} ${product.title}`) && !garment.test(product.title));
const families = [
  ["ma-1", (title) => title.includes("ma-1")],
  ["b-15", (title) => title.includes("b-15")],
  ["cwu", (title) => title.includes("cwu")],
  ["hoodie", (title) => title.includes("hoodie")],
];
const pairs = [];
const seen = new Set();

function add(label, left, leftIndex, right, rightIndex) {
  const id = `${label}:${left.handle}:${leftIndex}:${right.handle}:${rightIndex}`;
  if (seen.has(id) || left.handle === right.handle && label !== "same-product") return;
  seen.add(id);
  pairs.push({ id, label, left: left.handle, leftTitle: left.title, leftIndex, right: right.handle, rightTitle: right.title, rightIndex });
}

products.filter((product) => product.images.length > 1).sort((a, b) => a.handle.localeCompare(b.handle)).slice(0, 45)
  .forEach((product) => add("same-product", product, 0, product, 1));

for (const [, match] of families) {
  const group = products.filter((product) => match(product.title.toLowerCase())).sort((a, b) => a.handle.localeCompare(b.handle));
  let count = 0;
  for (let left = 0; left < group.length && count < 8; left += 1) {
    for (let right = left + 1; right < group.length && count < 8; right += 1) {
      add("similar-design", group[left], 0, group[right], 0);
      count += 1;
    }
  }
}

const colorWords = ["black", "olive", "navy", "brown", "green", "red", "blue", "yellow", "white", "grey", "gray", "khaki", "camo", "tan"];
const stemOf = (title) => title.toLowerCase().replace(/top gun®?/g, "").replace(new RegExp(`\\b(${colorWords.join("|")})\\b`, "g"), "").replace(/[^a-z0-9]+/g, " ").trim();
const stems = new Map();
for (const product of products) {
  const stem = stemOf(product.title);
  if (!stems.has(stem)) stems.set(stem, []);
  stems.get(stem).push(product);
}
for (const group of stems.values()) {
  if (group.length < 2) continue;
  for (let index = 1; index < group.length; index += 1) add("different-color", group[0], 0, group[index], 0);
}

for (let index = 0; index < 40 && garments.length && others.length; index += 1) {
  add("different-type", garments[index % garments.length], 0, others[index % others.length], 0);
}

if (pairs.length < 100) throw new Error(`검증 쌍이 ${pairs.length}개입니다.`);

for (const pair of pairs) {
  const leftProduct = products.find((product) => product.handle === pair.left);
  const rightProduct = products.find((product) => product.handle === pair.right);
  const left = await featuresFor(leftProduct.images[pair.leftIndex].list);
  const right = await featuresFor(rightProduct.images[pair.rightIndex].list);
  pair.imageSimilarity = bitSimilarity(left.imageHash, right.imageHash);
  pair.productSimilarity = bestProductSimilarity([left], [right]);
  pair.split = parseInt(createHash("sha256").update(pair.id).digest("hex").slice(0, 8), 16) % 10 < 7 ? "train" : "evaluation";
}

function metrics(rows, scoreName, threshold) {
  const positive = new Set(["same-product", "similar-design", "different-color"]);
  let recommended = 0;
  let truePositive = 0;
  let positiveCount = 0;
  let differentType = 0;
  let differentTypeRecommended = 0;
  for (const row of rows) {
    const score = row[scoreName];
    const isPositive = positive.has(row.label);
    if (isPositive) positiveCount += 1;
    if (row.label === "different-type") differentType += 1;
    if (score >= threshold) {
      recommended += 1;
      if (isPositive) truePositive += 1;
      if (row.label === "different-type") differentTypeRecommended += 1;
    }
  }
  const precision = recommended ? truePositive / recommended : 0;
  const recall = positiveCount ? truePositive / positiveCount : 0;
  return {
    threshold,
    pairs: rows.length,
    precision: Number(precision.toFixed(4)),
    recall: Number(recall.toFixed(4)),
    f1: Number((precision + recall ? (2 * precision * recall) / (precision + recall) : 0).toFixed(4)),
    differentTypeFalseRate: Number((differentType ? differentTypeRecommended / differentType : 0).toFixed(4)),
  };
}

function bestThreshold(rows, scoreName) {
  let best = null;
  for (let step = 10; step <= 19; step += 1) {
    const threshold = step / 20;
    const result = metrics(rows, scoreName, threshold);
    if (!best || result.f1 > best.f1 || (result.f1 === best.f1 && result.differentTypeFalseRate < best.differentTypeFalseRate)) best = result;
  }
  return best;
}

const train = pairs.filter((pair) => pair.split === "train");
const evaluation = pairs.filter((pair) => pair.split === "evaluation");
if (!train.length || !evaluation.length) throw new Error("학습용과 평가용 데이터가 분리되지 않았습니다.");
const dhashTrain = bestThreshold(train, "imageSimilarity");
const productTrain = bestThreshold(train, "productSimilarity");
const dhashEval = metrics(evaluation, "imageSimilarity", 0.75);
const dhashEvalTuned = metrics(evaluation, "imageSimilarity", dhashTrain.threshold);
const productEval = metrics(evaluation, "productSimilarity", productTrain.threshold);
const sameProductRecall = (rows, scoreName, threshold) => {
  const subset = rows.filter((row) => row.label === "same-product");
  return subset.length ? subset.filter((row) => row[scoreName] >= threshold).length / subset.length : 0;
};
const similarRecall = (rows, scoreName, threshold) => {
  const subset = rows.filter((row) => row.label === "similar-design");
  return subset.length ? subset.filter((row) => row[scoreName] >= threshold).length / subset.length : 0;
};
const improved = productEval.differentTypeFalseRate <= dhashEval.differentTypeFalseRate - 0.15
  && sameProductRecall(evaluation, "productSimilarity", productTrain.threshold) >= 0.7
  && similarRecall(evaluation, "productSimilarity", productTrain.threshold) >= similarRecall(evaluation, "imageSimilarity", 0.75);
const falseFriends = pairs
  .filter((pair) => pair.label === "different-type" && pair.imageSimilarity >= 0.75)
  .sort((a, b) => b.imageSimilarity - a.imageSimilarity)
  .slice(0, 8)
  .map((pair) => ({
    split: pair.split,
    left: pair.leftTitle,
    right: pair.rightTitle,
    imageSimilarity: Number(pair.imageSimilarity.toFixed(4)),
    productSimilarity: Number(pair.productSimilarity.toFixed(4)),
  }));

const report = {
  generatedFrom: "data/catalog.json",
  labelRule: "상품명, 상품 유형, 같은 상품의 다른 이미지 번호로 구분했습니다. 사람 평가나 디자인 사용권 판정이 아닙니다.",
  pairs: pairs.length,
  byLabel: pairs.reduce((counts, pair) => ({ ...counts, [pair.label]: (counts[pair.label] || 0) + 1 }), {}),
  trainPairs: train.length,
  evaluationPairs: evaluation.length,
  dhashAt75: { train: metrics(train, "imageSimilarity", 0.75), evaluation: dhashEval },
  dhashTunedOnTrain: { chosenOnTrain: dhashTrain, evaluation: dhashEvalTuned },
  productLocal: { chosenOnTrain: productTrain, evaluation: productEval },
  improvedOnEvaluation: improved,
  submittedForApproval: improved,
  applied: false,
  reason: improved
    ? "독립 평가에서 오추천이 줄었습니다. 운영자 승인 전에는 현재 추천 순서를 바꾸지 않습니다."
    : "독립 평가가 상품 형태 점수의 개선을 입증하지 못했습니다. 추천 순서와 75% 사진 해시 기준은 유지합니다.",
  falseFriends,
  models: MODEL_REVIEW,
  rows: pairs.map((pair) => ({
    id: pair.id,
    split: pair.split,
    label: pair.label,
    left: pair.left,
    right: pair.right,
    imageSimilarity: Number(pair.imageSimilarity.toFixed(4)),
    productSimilarity: Number(pair.productSimilarity.toFixed(4)),
  })),
};
writeFileSync(new URL("../data/vision-eval.json", import.meta.url), JSON.stringify(report));
console.log(JSON.stringify({
  pairs: report.pairs,
  byLabel: report.byLabel,
  trainPairs: report.trainPairs,
  evaluationPairs: report.evaluationPairs,
  dhashAt75: report.dhashAt75,
  productLocal: report.productLocal,
  improvedOnEvaluation: report.improvedOnEvaluation,
  falseFriends: report.falseFriends,
}, null, 2));
