import { mkdir, readFile, writeFile, stat } from 'node:fs/promises';
import path from 'node:path';
import sharp from 'sharp';

const archiveDir = path.resolve('archive/catalog/usa');
const webRoot = path.resolve('public/catalog/web');
const listDir = path.join(webRoot, 'list');
const detailDir = path.join(webRoot, 'detail');
const sampleOnly = process.argv.includes('--sample');

const detailOptions = { width: 1100, height: 1400, quality: 68 };
const listOptions = { width: 480, height: 600, quality: 62 };

async function encode(input, output, options) {
  await sharp(input, { failOn: 'none', animated: false })
    .rotate()
    .resize({ width: options.width, height: options.height, fit: 'inside', withoutEnlargement: true })
    .webp({ quality: options.quality, effort: 5, smartSubsample: false })
    .toFile(output);
}

const manifest = JSON.parse(await readFile(path.join(archiveDir, 'manifest.json'), 'utf8'));
const files = new Map();
for (const product of manifest) {
  for (const image of product.images || []) {
    if (!image.path || !image.sha256) continue;
    const name = path.basename(image.path);
    if (!files.has(image.sha256)) files.set(image.sha256, { name, title: product.title, handle: product.handle });
  }
}

let selected = [...files.entries()];
if (sampleOnly) {
  const wanted = [];
  const pick = (test) => {
    const found = manifest.find((product) => test(product) && product.images?.some((image) => image.path));
    const image = found?.images?.find((item) => item.path);
    if (image) wanted.push(image.sha256);
  };
  pick((product) => /LEATHER/i.test(product.title || ''));
  pick((product) => /PATCH/i.test(product.title || ''));
  pick((product) => /TOPSPEED FLIGHT BOMBER/i.test(product.title || ''));
  selected = selected.filter(([hash]) => wanted.includes(hash));
}

await mkdir(listDir, { recursive: true });
await mkdir(detailDir, { recursive: true });
await mkdir(path.resolve('data'), { recursive: true });

let originalBytes = 0;
let listBytes = 0;
let detailBytes = 0;
let done = 0;
const samples = [];

async function convertOne(hash, file) {
  const input = path.join(archiveDir, file.name);
  const listOut = path.join(listDir, `${hash}.webp`);
  const detailOut = path.join(detailDir, `${hash}.webp`);
  const sourceStat = await stat(input);
  await encode(input, detailOut, detailOptions);
  await encode(input, listOut, listOptions);
  const listStat = await stat(listOut);
  const detailStat = await stat(detailOut);
  return { hash, file, sourceStat, listStat, detailStat, input, listOut, detailOut };
}

const queue = [...selected];
const workers = sampleOnly ? 1 : 4;
async function worker() {
  while (queue.length) {
    const next = queue.shift();
    if (!next) return;
    const [hash, file] = next;
    const result = await convertOne(hash, file);
    originalBytes += result.sourceStat.size;
    listBytes += result.listStat.size;
    detailBytes += result.detailStat.size;
    done += 1;
    if (sampleOnly || done % 100 === 0 || done === selected.length) {
      console.log(`${done}/${selected.length} ${file.title || file.handle}`);
    }
    if (sampleOnly) {
      samples.push({
        title: file.title,
        original: result.input,
        detail: result.detailOut,
        list: result.listOut,
        originalBytes: result.sourceStat.size,
        detailBytes: result.detailStat.size,
        listBytes: result.listStat.size,
      });
    }
  }
}
await Promise.all(Array.from({ length: workers }, () => worker()));

const report = {
  createdAt: new Date().toISOString(),
  sampleOnly,
  settings: { detail: detailOptions, list: listOptions },
  files: done,
  originalBytes,
  listBytes,
  detailBytes,
  webBytes: listBytes + detailBytes,
  samples,
};
await writeFile(path.resolve(sampleOnly ? 'archive/webp-sample-report.json' : 'data/optimization-report.json'), JSON.stringify(report, null, 2));
console.log(`original MB ${(originalBytes / 1024 / 1024).toFixed(1)} web MB ${((listBytes + detailBytes) / 1024 / 1024).toFixed(1)} list ${(listBytes / 1024 / 1024).toFixed(1)} detail ${(detailBytes / 1024 / 1024).toFixed(1)}`);
