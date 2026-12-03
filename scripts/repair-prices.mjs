import { chromium } from 'playwright';
import { readFile, writeFile } from 'node:fs/promises';

const products = JSON.parse(await readFile('archive/source/products-html.json', 'utf8'));
const missing = products.filter((item) => item.status === 'checked' && !item.variants?.some((variant) => typeof variant.price === 'number'));
const browser = await chromium.launch({ headless: true });
const page = await browser.newPage();
for (const item of missing) {
  const response = await page.goto(item.url, { waitUntil: 'domcontentloaded', timeout: 45000 });
  const extracted = await page.evaluate(() => {
    const ld = [...document.querySelectorAll('script[type="application/ld+json"]')].map((script) => {
      try { return JSON.parse(script.textContent || ''); } catch { return null; }
    }).find((value) => value && (value['@type'] === 'Product' || value['@type'] === 'ProductGroup'));
    if (!ld) return null;
    const nodes = Array.isArray(ld.hasVariant) ? ld.hasVariant : Array.isArray(ld.offers) ? ld.offers : ld.offers ? [ld] : [];
    const variants = nodes.map((node) => {
      const offer = node.offers?.price ? node.offers : node['@type'] === 'Offer' ? node : null;
      const price = offer?.price != null ? Math.round(Number(offer.price) * 100) : null;
      const idMatch = String(offer?.url || node['@id'] || '').match(/variant=(\d+)/);
      return {
        id: idMatch ? Number(idMatch[1]) : null,
        sku: node.sku || null,
        title: node.name || null,
        option1: null,
        option2: null,
        option3: null,
        price: Number.isFinite(price) ? price : null,
        compareAtPrice: null,
        available: offer?.availability ? String(offer.availability).endsWith('InStock') : null,
      };
    }).filter((variant) => variant.price != null);
    return {
      title: ld.name || null,
      productType: ld.category || null,
      vendor: ld.brand?.name || null,
      description: ld.description || null,
      variants,
    };
  });
  if (extracted?.variants?.length) {
    item.title = item.title || extracted.title;
    item.productType = item.productType || extracted.productType;
    item.vendor = item.vendor || extracted.vendor;
    item.description = item.description || extracted.description;
    item.variants = extracted.variants;
    console.log('recovered', item.title, extracted.variants[0].price);
  } else {
    console.log('still missing', response?.status(), item.title);
  }
}
await writeFile('archive/source/products-html.json', JSON.stringify(products));
await browser.close();
