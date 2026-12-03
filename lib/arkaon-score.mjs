import { bestProductSimilarity } from "./vision-features.mjs";

export const WEIGHTS = { design: 30, size: 25, color: 15, price: 20, material: 10 };
export const VISION = {
  method: "dhash-64",
  basis: "대표 목록 이미지를 9×8로 맞춘 뒤 회색조로 바꾸고, 각 칸을 오른쪽 칸과 비교한 64비트입니다. 이 값은 사진 해시 유사도이며 상품 디자인 확률이 아닙니다.",
  productMethod: "foreground-silhouette-color",
  productMethodPromoted: false,
  threshold: 0.75,
  limit: 4,
  identityConfirmed: false,
  designRightsConfirmed: false,
};

export function similarityBand(similarity) {
  if (similarity >= 0.95) return "same-design-candidate";
  if (similarity >= 0.85) return "priority";
  if (similarity >= 0.75) return "general";
  return "excluded";
}

const GENERIC = new Set(["all", "new-arrivals", "outlet", "best-sellers"]);
const SIZE_ORDER = ["XXS", "XS", "S", "M", "L", "XL", "2X", "3X", "4X", "5X", "6X"];
const COLOR_FAMILIES = [
  ["black", "black yellow", "black/red", "black silver", "black/white", "black/black", "red black", "red/black", "yellow/black", "white/black"],
  ["navy", "blue", "light blue", "royal", "royal/navy", "navy white", "navy/yellow", "green/navy"],
  ["olive", "green", "camo", "khaki", "olive/yellow"],
  ["brown", "dark brown", "cognac", "caramel", "tan", "stone", "whiskey", "cream", "brownish yellow", "brown/mustard"],
  ["red", "wine"],
  ["yellow", "mustard", "black yellow", "brownish yellow"],
  ["white", "cream", "white/black", "navy white"],
  ["grey", "gray"],
];
const MATERIAL_WORDS = ["nylon", "leather", "cotton", "wool", "fleece", "denim", "polyester", "canvas", "suede", "down", "waterproof", "insulated", "hood", "reversible"];

const norm = (value) => value?.trim().toLowerCase() || "";

function optionValues(product, name) {
  const option = (product.options || []).find((item) => item.name === name);
  return option?.values || [];
}

function strip(html) {
  return html.replace(/<[^>]+>/g, " ");
}

export function extractMaterials(text) {
  const haystack = norm(text);
  return MATERIAL_WORDS.filter((word) => haystack.includes(word));
}

export function toCandidate(product) {
  const text = `${product.title || ""} ${product.productType || ""} ${strip(product.descriptionHtml || "")}`;
  return {
    handle: product.handle,
    title: product.title,
    productType: product.productType || null,
    price: product.price ?? null,
    categories: (product.categories || []).map((item) => (typeof item === "string" ? item : item.handle)).filter((item) => !GENERIC.has(item)),
    colors: product.colors || optionValues(product, "Color"),
    sizes: product.sizes || optionValues(product, "Size"),
    materials: product.materials || extractMaterials(text),
    listImage: product.listImage || product.images?.[0]?.list || null,
    imageReady: product.imageReady ?? product.imageStatus === "ready",
    usAvailability: product.usAvailability || "unknown",
    domesticSale: product.domesticSale || "pending",
    domesticStock: product.domesticStock === "confirmed" ? "confirmed" : "unknown",
    domesticQuantity: Number.isInteger(product.domesticQuantity) ? product.domesticQuantity : null,
    imageHash: typeof product.imageHash === "string" ? product.imageHash : null,
    productFeatures: Array.isArray(product.productFeatures) ? product.productFeatures : null,
    supplyPath: product.supplyPath || "unspecified",
  };
}

export function imageSimilarity(left, right) {
  if (!left || !right || left.length !== right.length) return null;
  let different = 0;
  for (let index = 0; index < left.length; index += 1) if (left[index] !== right[index]) different += 1;
  return 1 - different / left.length;
}

export function canPurchase(item) {
  return item.domesticSale === "approved" && item.domesticStock === "confirmed" && Number.isInteger(item.domesticQuantity) && item.domesticQuantity > 0;
}

function designFit(source, item) {
  if (norm(source.productType) && norm(source.productType) === norm(item.productType)) return 1;
  const shared = item.categories.filter((category) => source.categories.includes(category)).length;
  if (shared >= 3) return 0.85;
  if (shared === 2) return 0.7;
  if (shared === 1) return 0.45;
  return 0;
}

function canonicalSize(value) {
  const text = norm(value).replace("xl", "x").replace(/\s*\([^)]*\)/g, "").toUpperCase();
  if (text === "2XL") return "2X";
  if (text === "3XL") return "3X";
  if (text === "4XL") return "4X";
  return text;
}

function sizeFit(wanted, sizes) {
  if (!wanted) return 0.5;
  const target = canonicalSize(wanted);
  const available = sizes.map(canonicalSize);
  if (available.includes(target)) return 1;
  const index = SIZE_ORDER.indexOf(target);
  if (index < 0) return 0;
  const near = available.some((size) => {
    const other = SIZE_ORDER.indexOf(size);
    return other >= 0 && Math.abs(other - index) === 1;
  });
  return near ? 0.45 : 0;
}

function colorFit(wanted, colors) {
  if (!wanted) return 0.5;
  const target = norm(wanted);
  const available = colors.map(norm);
  if (available.includes(target)) return 1;
  const family = COLOR_FAMILIES.find((group) => group.includes(target));
  if (family && available.some((color) => family.includes(color))) return 0.55;
  return 0;
}

function priceFit(sourcePrice, itemPrice) {
  if (sourcePrice == null || itemPrice == null || sourcePrice <= 0) return 0;
  const gap = Math.abs(sourcePrice - itemPrice) / sourcePrice;
  if (gap <= 0.15) return 1;
  if (gap <= 0.3) return 0.65;
  if (gap <= 0.5) return 0.35;
  return Math.max(0, 1 - gap);
}

function materialFit(source, item) {
  if (!source.length || !item.length) return 0.4;
  const shared = source.filter((word) => item.includes(word)).length;
  return shared / new Set([...source, ...item]).size;
}

function reason(parts) {
  const labels = ["디자인 이미지 유사"];
  if (parts.design >= 21) labels.push("동일 상품 유형");
  else if (parts.design > 0) labels.push("유사 컬렉션");
  if (parts.size >= 20) labels.push("사이즈 일치");
  else if (parts.size >= 10) labels.push("인접 사이즈");
  if (parts.color >= 8) labels.push("색상 유사");
  if (parts.price >= 10) labels.push("가격대 유사");
  if (parts.material >= 6) labels.push("소재·기능 유사");
  return labels.join(" · ") || "탐색 후보";
}

/** @param {Record<string, Record<string, {image: number, form: number | null}>> | null | undefined} [scores] */
export function rankAlternatives(sourceInput, products, selection = {}, scores = null) {
  const pool = products.map(toCandidate);
  const source = toCandidate(sourceInput);
  const indexed = pool.find((item) => item.handle === source.handle);
  if (!source.imageHash && indexed?.imageHash) source.imageHash = indexed.imageHash;
  if (!source.productFeatures && indexed?.productFeatures) source.productFeatures = indexed.productFeatures;
  return pool
    .filter((item) => item.handle !== source.handle && item.imageReady && item.price !== null && item.usAvailability !== "sold_out")
    .map((item) => {
      const remembered = scores?.[source.handle]?.[item.handle] || scores?.[item.handle]?.[source.handle] || null;
      const similarity = imageSimilarity(source.imageHash, item.imageHash) ?? remembered?.image ?? null;
      const form = bestProductSimilarity(source.productFeatures, item.productFeatures) ?? remembered?.form ?? null;
      const parts = {
        design: Math.round(designFit(source, item) * WEIGHTS.design),
        size: Math.round(sizeFit(selection.size, item.sizes) * WEIGHTS.size),
        color: Math.round(colorFit(selection.color, item.colors) * WEIGHTS.color),
        price: Math.round(priceFit(source.price, item.price) * WEIGHTS.price),
        material: Math.round(materialFit(source.materials, item.materials) * WEIGHTS.material),
      };
      return {
        item,
        parts,
        similarity,
        form,
        score: parts.design + parts.size + parts.color + parts.price + parts.material,
      };
    })
    .filter((row) => row.similarity !== null && row.similarity >= 0.75)
    .sort((a, b) => b.similarity - a.similarity || b.score - a.score || a.item.handle.localeCompare(b.item.handle))
    .slice(0, 4)
    .map((row) => ({
      handle: row.item.handle,
      title: row.item.title,
      price: row.item.price,
      listImage: row.item.listImage,
      parts: row.parts,
      score: row.score,
      imageSimilarity: row.similarity,
      imageSimilarityKind: "dhash",
      productSimilarity: row.form,
      band: similarityBand(row.similarity),
      identityConfirmed: false,
      designRightsConfirmed: false,
      supplyPath: row.item.supplyPath,
      purchasable: canPurchase(row.item),
      domesticStock: row.item.domesticStock === "confirmed" ? "확인" : "미확인",
      reason: reason(row.parts),
    }));
}

export function applyLearning(proposal) {
  if (!proposal || proposal.operatorApproved !== true || proposal.verified !== true) {
    return { ok: false, applied: false, reason: "운영자 승인과 검증 기록이 없으면 추천 기준을 바꾸지 않습니다." };
  }
  if (proposal.changesPrice || proposal.changesStock || proposal.changesPayment || proposal.changesLicense) {
    return { ok: false, applied: false, reason: "상품가격, 재고, 결제금액, 라이선스 권한은 추천 학습으로 바꾸지 않습니다." };
  }
  return { ok: false, applied: false, reason: "학습안은 기록만 되며 현재 추천 가중치는 유지됩니다." };
}
