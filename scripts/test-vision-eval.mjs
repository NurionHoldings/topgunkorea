import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const report = JSON.parse(readFileSync(new URL("../data/vision-eval.json", import.meta.url), "utf8"));
assert.ok(report.pairs >= 100);
assert.ok(report.trainPairs > 0 && report.evaluationPairs > 0);
assert.equal(report.applied, false);
assert.equal(report.submittedForApproval, report.improvedOnEvaluation);
assert.equal(report.dhashAt75.evaluation.threshold, 0.75);
assert.equal(report.models.find((item) => item.name === "CLIP").executed, false);
assert.equal(report.models.find((item) => item.name === "FashionCLIP").executed, false);
assert.equal(report.models.find((item) => item.name === "DINO").executed, false);
const positives = new Set(["same-product", "similar-design", "different-color"]);
const evaluation = report.rows.filter((row) => row.split === "evaluation");
const same = evaluation.filter((row) => row.label === "same-product");
const similar = evaluation.filter((row) => row.label === "similar-design");
const sameRecall = same.filter((row) => row.productSimilarity >= report.productLocal.chosenOnTrain.threshold).length / same.length;
const similarProduct = similar.filter((row) => row.productSimilarity >= report.productLocal.chosenOnTrain.threshold).length / similar.length;
const similarHash = similar.filter((row) => row.imageSimilarity >= 0.75).length / similar.length;
const expected = report.productLocal.evaluation.differentTypeFalseRate <= report.dhashAt75.evaluation.differentTypeFalseRate - 0.15
  && sameRecall >= 0.7
  && similarProduct >= similarHash
  && positives.size === 3;
assert.equal(report.improvedOnEvaluation, expected);
console.log("vision evaluation checks passed");
