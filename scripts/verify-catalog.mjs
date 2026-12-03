import { access, readdir, readFile, stat } from 'node:fs/promises';
import path from 'node:path';

const catalog = JSON.parse(await readFile('data/catalog.json', 'utf8'));
const errors = [];
const seen = new Set();
let referenced = 0;
for (const product of catalog.products) {
  if (product.onSale && !(product.compareAtPrice > product.price)) errors.push(`${product.handle} sale price is not lower than regular`);
  for (const variant of product.variants) {
    if (variant.compareAtPrice != null && variant.price != null && variant.compareAtPrice < variant.price) {
      errors.push(`${product.handle} compare-at below price`);
    }
  }
  if (product.handle === 'top-gun-sample-bomber' && product.images.length) errors.push('sample bomber has an image');
  for (const image of product.images) {
    referenced += 1;
    for (const file of [image.list, image.detail]) {
      seen.add(file);
      try { await access(path.join('public', file)); }
      catch { errors.push(`missing ${file}`); }
    }
  }
  if (product.domesticStock !== '미확인') errors.push(`${product.handle} domestic stock was filled`);
}
for (const banner of catalog.banners) {
  try { await access(path.join('public', banner.src)); }
  catch { errors.push(`missing banner ${banner.src}`); }
}
const files = await readdir('public/catalog/web', { recursive: true });
let webBytes = 0;
let webFiles = 0;
for (const file of files) {
  if (!String(file).endsWith('.webp')) continue;
  webFiles += 1;
  webBytes += (await stat(path.join('public/catalog/web', String(file)))).size;
}
const originalFiles = (await readdir('archive/catalog/usa')).filter((file) => !file.endsWith('.json'));
let originalBytes = 0;
for (const file of originalFiles) originalBytes += (await stat(path.join('archive/catalog/usa', file))).size;
const report = {
  products: catalog.products.length,
  readyImages: catalog.products.filter((product) => product.imageStatus === 'ready').length,
  unavailableImages: catalog.products.filter((product) => product.imageStatus === 'unavailable').map((product) => product.title),
  priced: catalog.products.filter((product) => product.price != null).length,
  onSale: catalog.products.filter((product) => product.onSale).length,
  soldOut: catalog.products.filter((product) => product.usAvailability === 'sold_out').length,
  referenced,
  originalFiles: originalFiles.length,
  originalMb: Number((originalBytes / 1024 / 1024).toFixed(1)),
  webFiles,
  webMb: Number((webBytes / 1024 / 1024).toFixed(1)),
  errors,
};
console.log(JSON.stringify(report, null, 2));
if (errors.length || catalog.products.length !== 181 || originalFiles.length !== 1698) process.exitCode = 1;
