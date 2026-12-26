import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { WEIGHTS, applyLearning, canPurchase, rankAlternatives } from "../lib/arkaon-score.mjs";

assert.equal(Object.values(WEIGHTS).reduce((sum, value) => sum + value, 0), 100);

const source = {
  imageHash: "1".repeat(64),
  handle: "ma1",
  title: "MA-1 nylon flight jacket",
  productType: "Bomber Jackets",
  price: 180,
  categories: [{ handle: "men" }],
  colors: ["Olive"],
  sizes: ["M", "L"],
  materials: ["nylon"],
  imageReady: true,
  usAvailability: "in_stock",
  domesticSale: "pending",
  domesticStock: "unknown",
  domesticQuantity: null,
};
const close = { ...source, handle: "cwu", title: "CWU nylon flight jacket", price: 190, colors: ["Olive"], sizes: ["M"], imageHash: `${"1".repeat(56)}${"0".repeat(8)}`, productType: "Hats" };
const far = { ...source, handle: "cap", title: "Cap", productType: "Bomber Jackets", price: 180, categories: [{ handle: "men" }], imageHash: "0".repeat(64) };
const approved = { ...source, handle: "stocked", domesticSale: "approved", domesticStock: "confirmed", domesticQuantity: 2, imageHash: `${"1".repeat(62)}${"0".repeat(2)}` };
const ranked = rankAlternatives(source, [source, close, far, approved], { color: "Olive", size: "M" });
assert.equal(ranked.some((item) => item.handle === "cap"), false);
const withoutHash = { ...source, imageHash: null };
const fromPool = rankAlternatives(withoutHash, [source, close, approved], { color: "Olive", size: "M" });
assert.equal(fromPool[0].handle, "stocked");
assert.equal(ranked[0].handle, "stocked");
assert.equal(ranked[0].band, "same-design-candidate");
assert.equal(ranked[0].identityConfirmed, false);
assert.equal(ranked[0].designRightsConfirmed, false);
assert.equal(ranked.find((item) => item.handle === "cwu").band, "priority");
assert.equal(ranked[0].reason.startsWith("디자인 이미지 유사"), true);
assert.equal(ranked[0].imageSimilarityKind, "dhash");
assert.equal(ranked[0].productSimilarity, null);
assert.equal(ranked.find((item) => item.handle === "cwu").purchasable, false);
assert.equal(ranked.find((item) => item.handle === "stocked").purchasable, true);
assert.ok(ranked.find((item) => item.handle === "stocked").parts.design === 30);
assert.equal(canPurchase(close), false);

const catalog = JSON.parse(readFileSync(new URL("../data/catalog.json", import.meta.url), "utf8"));
const live = rankAlternatives(catalog.products[0], catalog.products, { color: "Black", size: "M" });
assert.ok(live.length <= 4);
assert.ok(live.every((item) => item.purchasable === false && item.domesticStock === "미확인"));

const stripped = [source, close, far, approved].map((item) => ({ ...item, imageHash: null, productFeatures: null }));
const scores = {
  ma1: {
    cwu: { image: ranked.find((item) => item.handle === "cwu").imageSimilarity, form: null },
    stocked: { image: ranked.find((item) => item.handle === "stocked").imageSimilarity, form: null },
  },
};
const fromScores = rankAlternatives({ ...source, imageHash: null, productFeatures: null }, stripped, { color: "Olive", size: "M" }, scores);
assert.deepEqual(fromScores.map((item) => item.handle), ranked.map((item) => item.handle));
assert.equal(fromScores[0].imageSimilarityKind, "dhash");

const before = { ...WEIGHTS };
assert.equal(applyLearning({ operatorApproved: false }).applied, false);
assert.equal(applyLearning({ operatorApproved: true, verified: true, changesPrice: true }).applied, false);
assert.equal(applyLearning({ operatorApproved: true, verified: true, changesLicense: true }).applied, false);
assert.equal(applyLearning({ operatorApproved: true, verified: true }).applied, false);
assert.deepEqual(WEIGHTS, before);
console.log("arkaon score checks passed");
