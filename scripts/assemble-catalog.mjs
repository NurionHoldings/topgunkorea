import { mkdir, readFile, writeFile } from 'node:fs/promises';
import path from 'node:path';
import sharp from 'sharp';

const rate = {
  usdKrw: 1324.7,
  asOf: '2026-12-02',
  source: '서울외국환중개 매매기준율',
  publisher: '한국은행 ECOS·한국수출입은행 고시',
  note: '2026-12-02 매매기준율 USD 1 = KRW 1,324.70. IMF 대표환율은 다른 출처이므로 이 환산에 사용하지 않았다. 2026-12-03 매매기준율은 확인되지 않았다.',
};
const checkedAt = new Date().toISOString();
const bannerSlots = {
  'new-arrivals-men': 'men',
  mens: 'men',
  men: 'men',
  'new-arrivals-woman': 'women',
  womens: 'women',
  women: 'women',
  'new-arrivals-kids': 'kids',
  kids: 'kids',
  'new-arrivals-accessories': 'accessories',
  accessories: 'accessories',
};

function fromCents(value) {
  if (typeof value !== 'number' || !Number.isFinite(value) || value <= 0) return null;
  return Math.round(value) / 100;
}

function textToHtml(value) {
  if (!value || !String(value).trim()) return null;
  const escaped = String(value).replace(/[&<>]/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[char]));
  return `<p>${escaped.replace(/\n+/g, '</p><p>')}</p>`;
}

function summarize(variants) {
  const priced = variants.filter((variant) => variant.price != null);
  if (!priced.length) return { price: null, compareAtPrice: null, onSale: false };
  const chosen = [...priced].sort((a, b) => a.price - b.price)[0];
  const compareAtPrice = chosen.compareAtPrice != null && chosen.compareAtPrice > chosen.price ? chosen.compareAtPrice : null;
  return { price: chosen.price, compareAtPrice, onSale: compareAtPrice != null };
}

const manifest = JSON.parse(await readFile('archive/catalog/usa/manifest.json', 'utf8'));
const extracted = JSON.parse(await readFile('archive/source/products-html.json', 'utf8'));
const collectionPayload = JSON.parse(await readFile('archive/source/collections.json', 'utf8'));
const bannerRecords = JSON.parse(await readFile('archive/source/banners.json', 'utf8'));
const byHandle = new Map(manifest.map((entry) => [entry.handle, entry]));

await mkdir('public/catalog/web/banners', { recursive: true });
await mkdir('data', { recursive: true });

const banners = [];
for (const banner of bannerRecords) {
  if (!banner.file || !banner.hash) continue;
  const output = path.join('public/catalog/web/banners', `${banner.hash}.webp`);
  await sharp(banner.file, { failOn: 'none' })
    .rotate()
    .resize({ width: 2000, height: 1400, fit: 'inside', withoutEnlargement: true })
    .webp({ quality: 80, effort: 5, smartSubsample: false })
    .toFile(output);
  banners.push({
    slot: banner.slot,
    role: banner.role,
    alt: banner.alt || banner.slot,
    src: `/catalog/web/banners/${banner.hash}.webp`,
    method: banner.method || 'original',
  });
}

const categories = (collectionPayload.memberships || [])
  .filter((collection) => collection.handles?.length)
  .map((collection) => ({
    handle: collection.handle,
    title: collection.title || collection.handle,
    productCount: collection.handles.length,
    banner: banners.find((banner) => banner.slot === (bannerSlots[collection.handle] || collection.handle))?.src || null,
  }));
const categoryByHandle = new Map();
for (const collection of collectionPayload.memberships || []) {
  for (const handle of collection.handles || []) {
    const list = categoryByHandle.get(handle) || [];
    list.push({ handle: collection.handle, title: collection.title || collection.handle });
    categoryByHandle.set(handle, list);
  }
}

const errors = [];
const products = [];
for (const source of extracted) {
  const local = byHandle.get(source.handle);
  const variants = (source.variants || []).map((variant) => ({
    id: variant.id ?? null,
    sku: variant.sku || null,
    title: variant.title || null,
    option1: variant.option1 || null,
    option2: variant.option2 || null,
    option3: variant.option3 || null,
    price: fromCents(variant.price),
    compareAtPrice: fromCents(variant.compareAtPrice),
    available: typeof variant.available === 'boolean' ? variant.available : null,
  }));
  const optionNames = source.optionNames?.length
    ? source.optionNames
    : ['옵션 1', '옵션 2', '옵션 3'].slice(0, variants.some((variant) => variant.option3) ? 3 : variants.some((variant) => variant.option2) ? 2 : variants.some((variant) => variant.option1) ? 1 : 0);
  const options = optionNames.map((name, index) => ({
    name,
    values: [...new Set(variants.map((variant) => [variant.option1, variant.option2, variant.option3][index]).filter(Boolean))],
  })).filter((option) => option.values.length);
  const images = (local?.images || []).filter((image) => image.sha256 && image.path).map((image) => ({
    sha256: image.sha256,
    list: `/catalog/web/list/${image.sha256}.webp`,
    detail: `/catalog/web/detail/${image.sha256}.webp`,
  }));
  const availabilityValues = variants.map((variant) => variant.available).filter((value) => value != null);
  const usAvailability = source.status !== 'checked' ? 'unknown' : availabilityValues.length === 0 ? 'unknown' : availabilityValues.some(Boolean) ? 'in_stock' : 'sold_out';
  const price = summarize(variants);
  if (source.status !== 'checked') errors.push({ handle: source.handle, issue: 'page-failed', error: source.error || null });
  if (source.status === 'checked' && price.price == null) errors.push({ handle: source.handle, issue: 'price-missing' });
  if (!images.length) errors.push({ handle: source.handle, title: source.title || local?.title || null, issue: 'image-missing' });
  products.push({
    id: source.id ?? null,
    handle: source.handle,
    title: source.title || local?.title || source.handle,
    productType: source.productType || null,
    tags: [],
    vendor: source.vendor || null,
    descriptionHtml: textToHtml(source.description),
    sourceUrl: source.url || `https://topgunstore.com/products/${encodeURIComponent(source.handle)}`,
    checkedAt,
    currency: 'USD',
    ...price,
    usAvailability,
    domesticStock: '미확인',
    options,
    variants,
    images,
    imageStatus: images.length ? 'ready' : 'unavailable',
    categories: categoryByHandle.get(source.handle) || [],
  });
}

const catalog = { generatedAt: checkedAt, productCount: products.length, rate, banners, categories, products };
await writeFile('data/catalog.json', JSON.stringify(catalog));
await writeFile('data/catalog-errors.json', JSON.stringify(errors, null, 2));
console.log(`products ${products.length} priced ${products.filter((product) => product.price != null).length} categories ${categories.length} banners ${banners.length} errors ${errors.length}`);
