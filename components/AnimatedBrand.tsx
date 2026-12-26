"use client";

import { useEffect, useState } from "react";

const WORD = { x0: 62 / 283, x1: 219 / 283, y0: 11 / 98, y1: 51 / 98 };
const STAR = { x0: 78 / 283, x1: 202 / 283, y0: 74 / 98, y1: 97 / 98 };

function isMetal(red: number, green: number, blue: number) {
  const max = Math.max(red, green, blue);
  const min = Math.min(red, green, blue);
  const light = (red + green + blue) / 3;
  const saturation = max === 0 ? 0 : (max - min) / max;
  return light > 145 && saturation < 0.34;
}

function inBand(x: number, y: number, width: number, height: number, band: typeof WORD) {
  const xf = x / width;
  const yf = y / height;
  return xf >= band.x0 && xf <= band.x1 && yf >= band.y0 && yf <= band.y1;
}

async function textAndStarMask(src: string) {
  const response = await fetch(src);
  const text = await response.text();
  const match = text.match(/base64,([^"]+)/);
  const img = new Image();
  img.src = match ? `data:image/png;base64,${match[1]}` : src;
  await img.decode();
  const width = img.naturalWidth;
  const height = img.naturalHeight;
  const source = document.createElement("canvas");
  source.width = width;
  source.height = height;
  const ctx = source.getContext("2d", { willReadFrequently: true });
  if (!ctx) return "";
  ctx.drawImage(img, 0, 0);
  const frame = ctx.getImageData(0, 0, width, height);
  const mask = ctx.createImageData(width, height);
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const index = (y * width + x) * 4;
      const red = frame.data[index];
      const green = frame.data[index + 1];
      const blue = frame.data[index + 2];
      if (!isMetal(red, green, blue)) continue;
      if (!inBand(x, y, width, height, WORD) && !inBand(x, y, width, height, STAR)) continue;
      mask.data[index] = 255;
      mask.data[index + 1] = 255;
      mask.data[index + 2] = 255;
      mask.data[index + 3] = 255;
    }
  }
  ctx.putImageData(mask, 0, 0);
  return source.toDataURL("image/png");
}

export default function AnimatedBrand({ src, rainbow = false }: { src?: string; rainbow?: boolean }) {
  const url = src || "/brand/topgun-logo.svg";
  const [failed, setFailed] = useState(false);
  const [mask, setMask] = useState("");

  useEffect(() => {
    if (!rainbow) return;
    let cancel = false;
    textAndStarMask(url).then((value) => { if (!cancel && value) setMask(value); }).catch(() => {});
    return () => { cancel = true; };
  }, [rainbow, url]);

  const country = <span className={rainbow ? "tg-country tg-rainbow-label" : "tg-country"}>KOREA</span>;
  if (failed) return <span className="tg-motion"><span className={rainbow ? "tg-rainbow-label" : undefined}>TOP GUN</span>{country}</span>;

  return (
    <span className="tg-motion">
      <span className="tg-art">
        <img src={url} alt="TOP GUN" onError={() => setFailed(true)} />
        {mask ? <span className="tg-rainbow" style={{ maskImage: `url("${mask}")`, WebkitMaskImage: `url("${mask}")` }} aria-hidden="true" /> : null}
        <span className="tg-metal" aria-hidden="true" />
        <span className="tg-wing tg-left" aria-hidden="true" />
        <span className="tg-wing tg-right" aria-hidden="true" />
        <span className="tg-star" aria-hidden="true" />
        <span className="tg-bars" aria-hidden="true" />
      </span>
      {country}
    </span>
  );
}
