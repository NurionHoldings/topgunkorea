import { chromium } from 'playwright';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { requestPolicy, wait } from './request-policy.mjs';

const root = 'https://topgunstore.com';
const dir = 'archive/catalog/usa';
await mkdir(dir, { recursive: true });

const retryMissing = process.argv.includes('--retry-missing');
const browser = await chromium.launch({ headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, deviceScaleFactor: 2 });
const manifest = retryMissing ? JSON.parse(await readFile(`${dir}/manifest.json`, 'utf8')) : [];

function decodeHandle(slug) {
  try {
    return decodeURIComponent(slug);
  } catch {
    return slug;
  }
}

function failuresOf(items) {
  return items.flatMap((item) => {
    const images = item.images || [];
    const missing = images.filter((image) => !image.path);
    const failed = item.status !== 'checked' || images.length === 0 || missing.length > 0;
    if (!failed) return [];
    return [{
      handle: item.handle,
      url: item.url,
      title: item.title ?? null,
      status: item.status,
      error: item.error ?? null,
      saved: images.filter((image) => image.path).length,
      missing: missing.map((image) => ({ source: image.source ?? null, status: image.status ?? 'unavailable' })),
      checkedAt: item.checkedAt ?? null,
      note: '원본을 확보하지 못했습니다. 다른 상품 사진이나 생성 이미지로 대체하지 않습니다.',
    }];
  });
}

async function persist() {
  await writeFile(`${dir}/manifest.json`, JSON.stringify(manifest, null, 2));
  await writeFile(`${dir}/failures.json`, JSON.stringify(failuresOf(manifest), null, 2));
}

async function gotoPage(url) {
  let lastError;
  for (let attempt = 1; attempt <= requestPolicy.maxAttempts; attempt++) {
    try {
      await wait(requestPolicy.minGapMs);
      const response = await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 45000 });
      const status = response?.status() ?? 0;
      if (!requestPolicy.retryStatuses.includes(status)) return response;
      lastError = new Error(`HTTP ${status}`);
    } catch (error) {
      lastError = error;
    }
    if (attempt === requestPolicy.maxAttempts) throw lastError;
    const pause = requestPolicy.pauseMs(attempt, retryMissing);
    console.log(`retry ${attempt} ${url} after ${pause}ms`);
    await wait(pause);
  }
  throw lastError;
}

async function requestOk(url, timeout) {
  let response;
  for (let attempt = 1; attempt <= requestPolicy.maxAttempts; attempt++) {
    await wait(requestPolicy.minGapMs);
    response = await page.request.get(url, { timeout });
    if (!requestPolicy.retryStatuses.includes(response.status())) return response;
    if (attempt === requestPolicy.maxAttempts) return response;
    const pause = requestPolicy.pauseMs(attempt, retryMissing);
    console.log(`retry ${attempt} ${url} status ${response.status()} after ${pause}ms`);
    await wait(pause);
  }
  return response;
}

try {
  const links = new Set();
  if (retryMissing) {
    for (const item of manifest) {
      if (item.status !== 'checked') links.add(item.handle);
    }
    console.log(`retry missing ${links.size}`);
    await wait(20000);
  }
  for (let n = 1; !retryMissing && n <= 30; n++) {
    await gotoPage(`${root}/collections/all?page=${n}`);
    const found = await page.locator('a[href*="/products/"]').evaluateAll((elements) =>
      elements.map((element) => new URL(element.href).pathname.split('/products/').pop()).filter(Boolean)
    );
    let added = 0;
    for (const slug of found) {
      const handle = decodeHandle(slug);
      if (!links.has(handle)) {
        links.add(handle);
        added++;
      }
    }
    console.log(`list page ${n}: added ${added}, total ${links.size}`);
    if (!added) break;
  }

  let index = 0;
  for (const handle of links) {
    index += 1;
    const url = `${root}/products/${encodeURIComponent(handle)}`;
    try {
      await gotoPage(url);
      const response = await requestOk(`${url}.js`, 20000);
      const product = response.ok() ? await response.json() : null;
      const candidates = product?.images || [];
      const images = [];
      for (const raw of candidates) {
        const source = new URL(raw, root).href;
        let bytes;
        let ext;
        let method;
        try {
          const imageResponse = await requestOk(source, 20000);
          const mime = imageResponse.headers()['content-type'] || '';
          if (!imageResponse.ok() || !/^image\/(jpeg|png|webp)/i.test(mime)) throw new Error('invalid image response');
          bytes = await imageResponse.body();
          if (bytes.length < 1024) throw new Error('image too small');
          ext = mime.includes('jpeg') ? 'jpg' : mime.includes('webp') ? 'webp' : 'png';
          method = 'original';
        } catch {
          const filename = decodeHandle(new URL(source).pathname.split('/').pop() || '');
          const imgs = page.locator('img');
          const count = await imgs.count();
          for (let j = 0; j < count; j++) {
            const element = imgs.nth(j);
            const match = await element.evaluate((node, name) =>
              [node.currentSrc, node.src, node.getAttribute('srcset'), node.getAttribute('data-src')]
                .some((value) => value && value.includes(name)), filename);
            if (!match) continue;
            try {
              await element.scrollIntoViewIfNeeded();
              await element.evaluate((node) => node.decode());
              if (!await element.isVisible()) continue;
              bytes = await element.screenshot({ timeout: 10000 });
              ext = 'png';
              method = 'capture';
              break;
            } catch {}
          }
        }
        if (!bytes) {
          images.push({ source, status: 'unavailable' });
          continue;
        }
        const hash = createHash('sha256').update(bytes).digest('hex');
        const file = `${hash}.${ext}`;
        await writeFile(`${dir}/${file}`, bytes);
        images.push({ source, path: `/catalog/usa/${file}`, method, sha256: hash });
      }
      const status = product ? 'checked' : 'metadata-unavailable';
      const entry = {
        handle,
        url,
        title: product?.title ?? null,
        images,
        checkedAt: new Date().toISOString(),
        status,
      };
      const existing = manifest.findIndex((item) => item.handle === handle);
      if (existing >= 0) manifest[existing] = entry;
      else manifest.push(entry);
      const saved = images.filter((image) => image.path).length;
      console.log(`${index}/${links.size} ${status} ${saved}/${images.length} ${product?.title || handle}`);
    } catch (error) {
      const entry = { handle, url, title: null, images: [], status: 'failed', error: String(error), checkedAt: new Date().toISOString() };
      const existing = manifest.findIndex((item) => item.handle === handle);
      if (existing >= 0) manifest[existing] = entry;
      else manifest.push(entry);
      console.log(`${index}/${links.size} failed ${handle} ${error}`);
    }
    await persist();
    await wait(retryMissing ? 5000 : 300);
  }
} finally {
  await browser.close();
  await persist();
  const failed = failuresOf(manifest).length;
  console.log(`done products ${manifest.length}, failures ${failed}`);
}
