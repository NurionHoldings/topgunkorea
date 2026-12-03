import sharp from "sharp";
import { featuresFromRgba } from "../lib/vision-features.mjs";

export async function describeImage(file) {
  const gray = await sharp(file).resize(9, 8, { fit: "cover", position: "centre" }).grayscale().raw().toBuffer();
  let imageHash = "";
  for (let y = 0; y < 8; y += 1) {
    for (let x = 0; x < 8; x += 1) imageHash += gray[y * 9 + x] < gray[y * 9 + x + 1] ? "1" : "0";
  }
  const { data, info } = await sharp(file).resize(64, 64, { fit: "cover", position: "centre" }).removeAlpha().raw().toBuffer({ resolveWithObject: true });
  return { imageHash, ...featuresFromRgba(data, info.width, info.height) };
}
