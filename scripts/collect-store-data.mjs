import { chromium } from 'playwright';
import { createHash } from 'node:crypto';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { requestPolicy, wait } from './request-policy.mjs';

const root = 'https://topgunstore.com';
const manifest = JSON.parse(await readFile('archive/catalog/usa/manifest.json', 'utf8'));
const handles = manifest.map((entry) => entry.handle);
await mkdir('archive/source', { recursive: true });
await mkdir('archive/banners', { recursive: true });

const browser = await chromium.launch({ headless: true });
const context = await browser.newContext();
const pages = [];
for (let index = 0; index < requestPolicy.maxConcurrentPages; index++) pages.push(await context.newPage());

async function gotoLimited(page, url) {
  let response;
  for (let attempt = 1; attempt <= requestPolicy.maxAttempts; attempt += 1) {
    await wait(attempt === 1 ? requestPolicy.minGapMs : requestPolicy.pauseMs(attempt - 1));
    response = await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 45000 });
    const status = response?.status() || 0;
    if (!requestPolicy.retryStatuses.includes(status)) return response;
  }
  return response;
}

function decodeHandle(value) {
  try { return decodeURIComponent(value); } catch { return value; }
}

async function readProduct(page, handle) {
  const url = `${root}/products/${encodeURIComponent(handle)}`;
  const response = await gotoLimited(page, url);
  if (!response || !response.ok()) return { handle, url, status: 'failed', error: `HTTP ${response?.status() || 0}` };
  return page.evaluate(({ handle: productHandle, url: productUrl }) => {
    const variantsScript = [...document.querySelectorAll('script[type="application/json"]')].map((script) => {
      try { return JSON.parse(script.textContent || ''); } catch { return null; }
    }).find((value) => Array.isArray(value) && value[0] && Object.prototype.hasOwnProperty.call(value[0], 'price'));
    const ld = [...document.querySelectorAll('script[type="application/ld+json"]')].map((script) => {
      try { return JSON.parse(script.textContent || ''); } catch { return null; }
    }).find((value) => value && (value['@type'] === 'Product' || value['@type'] === 'ProductGroup'));
    const optionNames = [...document.querySelectorAll('.product-form__input legend')].map((legend) => (legend.childNodes[0]?.textContent || legend.textContent || '').trim()).filter(Boolean);
    const idMatch = document.documentElement.innerHTML.match(/"product"\s*:\s*\{[^{}]*"id"\s*:\s*(\d+)/) || document.documentElement.innerHTML.match(/data-product-id="(\d+)"/);
    return {
      handle: productHandle,
      url: productUrl,
      status: 'checked',
      id: idMatch ? Number(idMatch[1]) : null,
      title: ld?.name || document.querySelector('h1')?.textContent?.trim() || null,
      productType: ld?.category || null,
      vendor: ld?.brand?.name || null,
      description: ld?.description || null,
      optionNames,
      variants: (variantsScript || []).map((variant) => ({
        id: variant.id ?? null,
        sku: variant.sku || null,
        title: variant.title || null,
        option1: variant.option1 || null,
        option2: variant.option2 || null,
        option3: variant.option3 || null,
        price: typeof variant.price === 'number' ? variant.price : null,
        compareAtPrice: typeof variant.compare_at_price === 'number' ? variant.compare_at_price : null,
        available: typeof variant.available === 'boolean' ? variant.available : null,
      })),
    };
  }, { handle, url });
}

const products = new Array(handles.length);
let cursor = 0;
let done = 0;
async function worker(page) {
  while (cursor < handles.length) {
    const index = cursor;
    cursor += 1;
    try {
      products[index] = await readProduct(page, handles[index]);
    } catch (error) {
      products[index] = { handle: handles[index], status: 'failed', error: String(error) };
    }
    done += 1;
    if (done % 20 === 0 || done === handles.length) console.log(`products ${done}/${handles.length}`);
  }
}
await Promise.all(pages.map((page) => worker(page)));
await writeFile('archive/source/products-html.json', JSON.stringify(products));

const listPage = pages[0];
const home = await listPage.goto(root, { waitUntil: 'domcontentloaded', timeout: 45000 });
console.log('home', home?.status());
const collectionHrefs = await listPage.locator('a[href*="/collections/"]').evaluateAll((elements) => elements.map((element) => element.getAttribute('href')).filter(Boolean));
const collectionHandles = [];
for (const href of collectionHrefs) {
  const handle = href.split('/collections/')[1]?.split(/[?#]/)[0];
  if (handle && !collectionHandles.includes(handle)) collectionHandles.push(handle);
}
const memberships = [];
for (const handle of collectionHandles) {
  const found = new Set();
  let title = '';
  for (let pageNumber = 1; pageNumber <= 20; pageNumber++) {
    const response = await gotoLimited(listPage, `${root}/collections/${handle}?page=${pageNumber}`);
    if (!response || response.status() === 404) break;
    if (pageNumber === 1) title = (await listPage.locator('h1').first().textContent().catch(() => null))?.trim() || '';
    const batch = await listPage.locator('a[href*="/products/"]').evaluateAll((elements) => elements.map((element) => {
      const slug = new URL(element.href).pathname.split('/products/').pop();
      return slug || '';
    }).filter(Boolean));
    let added = 0;
    for (const slug of batch) {
      const productHandle = decodeHandle(slug);
      if (!found.has(productHandle)) {
        found.add(productHandle);
        added += 1;
      }
    }
    if (!added) break;
  }
  memberships.push({ handle, title: title || handle, handles: [...found] });
  console.log('collection', handle, found.size);
}
await writeFile('archive/source/collections.json', JSON.stringify({ memberships }));

const bannerPage = pages[1];
const known = [
  ['men', 'https://topgunstore.com/cdn/shop/files/mens_banner_again.png?v=1786374858&width=2000'],
  ['women', 'https://topgunstore.com/cdn/shop/files/back_airplane.png?v=1794339810&width=2000'],
  ['kids', 'https://topgunstore.com/cdn/shop/files/HALLOWEEN_2.png?v=1794339495&width=2000'],
  ['accessories', 'https://topgunstore.com/cdn/shop/files/edba4f21-a3d4-4eec-8d8c-780bf13941a2.png?v=1794339539&width=2000'],
];
const banners = [];
async function saveOriginal(url) {
  const response = await bannerPage.request.get(url, { timeout: 30000 });
  const mime = response.headers()['content-type'] || '';
  if (!response.ok() || !/^image\/(jpeg|png|webp)/i.test(mime)) throw new Error(`HTTP ${response.status()} ${mime}`);
  const bytes = await response.body();
  if (bytes.length < 1024) throw new Error('image too small');
  const hash = createHash('sha256').update(bytes).digest('hex');
  const ext = mime.includes('png') ? 'png' : mime.includes('webp') ? 'webp' : 'jpg';
  const file = path.join('archive/banners', `${hash}.${ext}`);
  await writeFile(file, bytes);
  return { hash, ext, bytes: bytes.length, file, method: 'original' };
}
for (const [slot, url] of known) {
  try {
    banners.push({ slot, role: 'collection-banner', source: url, ...(await saveOriginal(url)) });
    console.log('banner', slot);
  } catch (error) {
    banners.push({ slot, role: 'collection-banner', source: url, status: 'unavailable', error: String(error) });
    console.log('banner failed', slot, String(error));
  }
}
await bannerPage.goto(root, { waitUntil: 'networkidle', timeout: 45000 }).catch(() => bannerPage.goto(root, { waitUntil: 'domcontentloaded', timeout: 45000 }));
const heroImages = await bannerPage.locator('img').evaluateAll((elements) => elements.map((element) => ({
  src: element.currentSrc || element.src || '',
  width: element.naturalWidth || 0,
  alt: element.alt || '',
})).filter((image) => image.src.includes('/cdn/shop/') && image.width >= 1000));
for (const image of heroImages.slice(0, 4)) {
  if (banners.some((banner) => banner.source?.split('?')[0] === image.src.split('?')[0])) continue;
  try {
    banners.push({ slot: 'home', role: 'home-banner', source: image.src, alt: image.alt, ...(await saveOriginal(image.src)) });
    console.log('home banner', image.alt);
  } catch (error) {
    banners.push({ slot: 'home', role: 'home-banner', source: image.src, alt: image.alt, status: 'unavailable', error: String(error) });
    console.log('home banner failed', String(error));
  }
}
await writeFile('archive/source/banners.json', JSON.stringify(banners, null, 2));
await browser.close();
const failed = products.filter((product) => product?.status !== 'checked').length;
console.log(`done products ${products.length} failed ${failed} collections ${memberships.length} banners ${banners.filter((banner) => banner.file).length}`);
