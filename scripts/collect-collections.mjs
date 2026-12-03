import { chromium } from 'playwright';
import { writeFile } from 'node:fs/promises';

const root = 'https://topgunstore.com';
function decodeHandle(value) {
  try { return decodeURIComponent(value); } catch { return value; }
}
const browser = await chromium.launch({ headless: true });
const page = await browser.newPage();
await page.goto(root, { waitUntil: 'domcontentloaded', timeout: 45000 });
const hrefs = await page.locator('a[href*="/collections/"]').evaluateAll((elements) => elements.map((element) => element.getAttribute('href')).filter(Boolean));
const collectionHandles = [];
for (const href of hrefs) {
  const handle = href.split('/collections/')[1]?.split(/[?#]/)[0];
  if (handle && !collectionHandles.includes(handle)) collectionHandles.push(handle);
}
const memberships = [];
for (const handle of collectionHandles) {
  const found = new Set();
  let title = '';
  for (let pageNumber = 1; pageNumber <= 15; pageNumber++) {
    const response = await page.goto(`${root}/collections/${handle}?page=${pageNumber}`, { waitUntil: 'domcontentloaded', timeout: 45000 });
    if (!response || response.status() === 404) break;
    await page.waitForTimeout(800);
    if (pageNumber === 1) title = (await page.locator('h1').first().textContent().catch(() => null))?.trim() || '';
    const batch = await page.locator('a[href*="/products/"]').evaluateAll((elements) => elements.map((element) => new URL(element.href).pathname.split('/products/').pop()).filter(Boolean));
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
  console.log('collection', handle, found.size, title);
}
await writeFile('archive/source/collections.json', JSON.stringify({ memberships }));
await browser.close();
console.log('collections', memberships.length, 'with products', memberships.filter((item) => item.handles.length).length);
