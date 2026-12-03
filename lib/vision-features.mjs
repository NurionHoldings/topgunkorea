export function bitSimilarity(left, right) {
  if (!left || !right || left.length !== right.length) return null;
  let different = 0;
  for (let index = 0; index < left.length; index += 1) if (left[index] !== right[index]) different += 1;
  return 1 - different / left.length;
}

export function productSimilarity(left, right) {
  if (!left || !right) return null;
  const shape = bitSimilarity(left.silhouette, right.silhouette);
  if (shape === null || left.color?.length !== right.color?.length) return null;
  let color = 0;
  for (let index = 0; index < left.color.length; index += 1) color += Math.min(left.color[index], right.color[index]);
  const pattern = 1 - Math.min(1, Math.abs(left.pattern - right.pattern));
  return 0.55 * shape + 0.3 * color + 0.15 * pattern;
}

export function bestProductSimilarity(leftFeatures, rightFeatures) {
  if (!leftFeatures?.length || !rightFeatures?.length) return null;
  let best = null;
  for (const left of leftFeatures) {
    for (const right of rightFeatures) {
      const score = productSimilarity(left, right);
      if (score !== null && (best === null || score > best)) best = score;
    }
  }
  return best;
}

export function featuresFromRgba(data, width, height) {
  const cells = 16;
  const cellWidth = width / cells;
  const cellHeight = height / cells;
  const counts = Array.from({ length: cells * cells }, () => ({ foreground: 0, total: 0 }));
  const histogram = Array(8).fill(0);
  let foreground = 0;
  let luminanceSum = 0;
  let luminanceSquare = 0;
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const offset = (y * width + x) * 3;
      const red = data[offset];
      const green = data[offset + 1];
      const blue = data[offset + 2];
      const luminance = 0.299 * red + 0.587 * green + 0.114 * blue;
      const chroma = Math.max(red, green, blue) - Math.min(red, green, blue);
      const cell = Math.min(cells - 1, Math.floor(y / cellHeight)) * cells + Math.min(cells - 1, Math.floor(x / cellWidth));
      counts[cell].total += 1;
      if (luminance >= 225 && chroma <= 18) continue;
      counts[cell].foreground += 1;
      foreground += 1;
      luminanceSum += luminance;
      luminanceSquare += luminance * luminance;
      histogram[colorBin(red, green, blue, luminance, chroma)] += 1;
    }
  }
  const mean = foreground ? luminanceSum / foreground : 0;
  const variance = foreground ? Math.max(0, luminanceSquare / foreground - mean * mean) : 0;
  return {
    silhouette: counts.map((cell) => (cell.foreground / cell.total > 0.25 ? "1" : "0")).join(""),
    color: histogram.map((value) => (foreground ? Number((value / foreground).toFixed(4)) : 0)),
    pattern: Number((Math.min(1, Math.sqrt(variance) / 128)).toFixed(4)),
  };
}

function colorBin(red, green, blue, luminance, chroma) {
  if (luminance < 45) return 0;
  if (chroma < 18) return luminance > 200 ? 1 : 2;
  const max = Math.max(red, green, blue);
  const range = max - Math.min(red, green, blue) || 1;
  let hue = 0;
  if (max === red) hue = ((green - blue) / range) % 6;
  else if (max === green) hue = (blue - red) / range + 2;
  else hue = (red - green) / range + 4;
  hue *= 60;
  if (hue < 0) hue += 360;
  if (hue < 30 || hue >= 330) return 3;
  if (hue < 75) return 4;
  if (hue < 165) return 5;
  if (hue < 255) return 6;
  return 7;
}

export const MODEL_REVIEW = [
  {
    name: "dHash",
    role: "동일 사진과 중복 이미지 탐색",
    local: true,
    executed: true,
    limit: "흰 배경의 촬영 구도가 비슷하면 다른 상품도 높게 나올 수 있습니다.",
  },
  {
    name: "foreground-silhouette-color",
    role: "실루엣, 전경 색, 명암 분산",
    local: true,
    executed: true,
    limit: "자수, 패치, 로고, 질감은 분리하지 못합니다. 흰 상품은 배경과 섞일 수 있습니다.",
  },
  {
    name: "CLIP",
    role: "일반 이미지 문장 특징",
    local: true,
    executed: false,
    reason: "가중치가 저장소에 없고 이번 검증에서 내려받지 않았습니다. 유료 API는 호출하지 않았습니다.",
  },
  {
    name: "FashionCLIP",
    role: "의류 이미지 특징",
    local: true,
    executed: false,
    reason: "로컬 가중치가 없고 패션 전용 모델 설치를 승인받지 않았습니다.",
  },
  {
    name: "DINO",
    role: "자기지도 시각 특징",
    local: true,
    executed: false,
    reason: "로컬 가중치가 없고 이번 검증에서 실행하지 않았습니다.",
  },
];
