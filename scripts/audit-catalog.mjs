import { existsSync, readdirSync, readFileSync, statSync, writeFileSync, mkdirSync } from "node:fs";
import path from "node:path";

const catalog = JSON.parse(readFileSync("data/catalog.json", "utf8"));
const errors = [];
const notes = [];
const rate = catalog.rate?.usdKrw;
const expectedRate = 1324.7;

function krw(usd) {
  return Math.round(usd * rate);
}

if (catalog.productCount !== 181 || catalog.products.length !== 181) {
  errors.push(`product count ${catalog.products.length}, declared ${catalog.productCount}`);
}
if (rate !== expectedRate) errors.push(`rate ${rate} is not the verified 2026-12-02 rate ${expectedRate}`);
if (catalog.rate?.asOf !== "2026-12-02") errors.push(`rate date ${catalog.rate?.asOf}`);
if (catalog.rate?.source !== "서울외국환중개 매매기준율") errors.push(`rate source ${catalog.rate?.source}`);
if (String(catalog.rate?.source || "").includes("IMF")) errors.push("IMF rate name is mixed into the applied source");

const handles = new Map();
const shaOwners = new Map();
let priced = 0;
let onSale = 0;
let soldOut = 0;
let missingPrice = 0;
let missingImage = 0;
let referenced = 0;
let missingFiles = 0;
let domesticWrong = 0;
let saleInvariant = 0;
let roundingDrift = 0;
const membership = new Map();

for (const product of catalog.products) {
  if (handles.has(product.handle)) errors.push(`duplicate handle ${product.handle}`);
  handles.set(product.handle, (handles.get(product.handle) || 0) + 1);
  if (product.price == null) missingPrice += 1;
  else priced += 1;
  if (product.onSale) onSale += 1;
  if (product.usAvailability === "sold_out") soldOut += 1;
  if (product.domesticStock !== "미확인") domesticWrong += 1;
  if (product.onSale && !(product.compareAtPrice > product.price)) saleInvariant += 1;
  if (product.price != null) {
    const converted = krw(product.price);
    const again = Math.round(product.price * rate);
    if (converted !== again) roundingDrift += 1;
  }
  if (product.imageStatus !== "ready" || product.images.length === 0) missingImage += 1;
  for (const image of product.images || []) {
    for (const file of [image.list, image.detail]) {
      referenced += 1;
      const local = path.join("public", file.replace(/^\//, ""));
      if (!existsSync(local)) missingFiles += 1;
    }
    const owners = shaOwners.get(image.sha256) || [];
    if (!owners.includes(product.handle)) owners.push(product.handle);
    shaOwners.set(image.sha256, owners);
  }
  for (const category of product.categories || []) {
    const list = membership.get(category.handle) || [];
    list.push(product.handle);
    membership.set(category.handle, list);
  }
}

const sharedImages = [...shaOwners.entries()].filter(([, owners]) => owners.length > 1);
if (sharedImages.length) notes.push(`${sharedImages.length} image hashes are used by more than one product`);
if (saleInvariant) errors.push(`${saleInvariant} sale flags fail compare-at > price`);
if (domesticWrong) errors.push(`${domesticWrong} products do not keep domestic stock as 미확인`);
if (missingFiles) errors.push(`${missingFiles} referenced web images are missing`);
if (roundingDrift) errors.push(`${roundingDrift} KRW values are not stable under Math.round`);

const categoryProblems = [];
for (const category of catalog.categories) {
  const members = membership.get(category.handle) || [];
  const unique = new Set(members);
  if (unique.size !== members.length) categoryProblems.push(`${category.handle} lists a product more than once`);
  if (category.productCount !== unique.size) categoryProblems.push(`${category.handle} count ${category.productCount} != ${unique.size}`);
}
errors.push(...categoryProblems);

const multiCollection = [...handles.keys()].filter((handle) => {
  const product = catalog.products.find((item) => item.handle === handle);
  return (product.categories || []).length > 1;
}).length;

let webFiles = 0;
let webBytes = 0;
function walk(dir) {
  if (!existsSync(dir)) return;
  for (const entry of readdirSync(dir)) {
    const full = path.join(dir, entry);
    const stat = statSync(full);
    if (stat.isDirectory()) walk(full);
    else if (entry.endsWith(".webp")) {
      webFiles += 1;
      webBytes += stat.size;
    }
  }
}
walk("public/catalog/web");

let originalFiles = 0;
let originalBytes = 0;
const originalDir = "archive/catalog/usa";
if (existsSync(originalDir)) {
  for (const entry of readdirSync(originalDir)) {
    if (!/\.(jpe?g|png|webp)$/i.test(entry)) continue;
    originalFiles += 1;
    originalBytes += statSync(path.join(originalDir, entry)).size;
  }
} else {
  notes.push("original archive is not on this machine");
}

const sample = catalog.products.find((product) => product.handle === "top-gun-sample-bomber");
if (!sample) errors.push("TOP GUN SAMPLE BOMBER is missing");
else {
  if (sample.images.length || sample.imageStatus !== "unavailable") errors.push("SAMPLE BOMBER has images");
  if (sample.price !== 60 || Math.round(sample.price * rate) !== 79482) errors.push(`SAMPLE BOMBER conversion ${sample.price}`);
}

let sourceCompared = 0;
let sourceMismatch = 0;
const sourcePath = "archive/source/products-html.json";
if (existsSync(sourcePath)) {
  const source = JSON.parse(readFileSync(sourcePath, "utf8"));
  const byHandle = new Map(source.filter(Boolean).map((item) => [item.handle, item]));
  for (const product of catalog.products) {
    const raw = byHandle.get(product.handle);
    if (!raw || raw.status !== "checked") continue;
    const dollars = (raw.variants || []).map((variant) => (typeof variant.price === "number" ? Math.round(variant.price) / 100 : null)).filter((value) => value != null);
    if (!dollars.length) continue;
    sourceCompared += 1;
    const min = Math.min(...dollars);
    if (product.price !== min) {
      sourceMismatch += 1;
      if (sourceMismatch <= 8) errors.push(`${product.handle} price ${product.price} != source ${min}`);
    }
  }
} else {
  notes.push("saved product HTML is not on this machine, so prices were checked inside the catalog only");
}

const examples = catalog.products.filter((product) => product.price != null).slice(0, 3).map((product) => ({
  title: product.title,
  usd: product.price,
  krw: krw(product.price),
  formula: `Math.round(${product.price} × ${rate})`,
}));

const report = {
  checkedAt: new Date().toISOString(),
  products: catalog.products.length,
  priced,
  missingPrice,
  onSale,
  soldOut,
  missingImage,
  sampleBomber: sample ? { price: sample.price, usAvailability: sample.usAvailability, images: sample.images.length } : null,
  categories: catalog.categories.length,
  categoriesWithProducts: catalog.categories.filter((category) => category.productCount > 0).length,
  productsInMultipleCollections: multiCollection,
  duplicateHandles: [...handles.values()].filter((count) => count > 1).length,
  referencedImages: referenced,
  missingFiles,
  sharedImageHashes: sharedImages.length,
  webFiles,
  webMb: Math.round((webBytes / 1024 / 1024) * 10) / 10,
  originalFiles,
  originalMb: Math.round((originalBytes / 1024 / 1024) * 10) / 10,
  rate: catalog.rate,
  rounding: "KRW = Math.round(USD × 1324.70). Positive halves round away from zero.",
  examples,
  sourceCompared,
  sourceMismatch,
  domesticStock: "미확인",
  notes,
  errors,
};

mkdirSync("data", { recursive: true });
writeFileSync("data/audit-report.json", JSON.stringify(report, null, 2));
console.log(JSON.stringify({ products: report.products, priced, onSale, soldOut, webMb: report.webMb, originalMb: report.originalMb, sourceCompared, sourceMismatch, errors: errors.length, notes }, null, 2));
if (errors.length) process.exitCode = 1;
