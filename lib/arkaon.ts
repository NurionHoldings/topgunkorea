import type { CatalogProduct } from "./types";
import { rankAlternatives } from "./arkaon-score.mjs";

export type Alternative = ReturnType<typeof rankAlternatives>[number];

export function defaultSelection(product: CatalogProduct) {
  const first = product.variants.find((variant) => variant.available) || product.variants[0];
  const values = first ? [first.option1, first.option2, first.option3] : [];
  const colorIndex = product.options.findIndex((option) => option.name === "Color");
  const sizeIndex = product.options.findIndex((option) => option.name === "Size");
  return {
    color: colorIndex >= 0 ? values[colorIndex] || null : null,
    size: sizeIndex >= 0 ? values[sizeIndex] || null : null,
  };
}

export function alternatives(
  source: CatalogProduct,
  products: CatalogProduct[],
  selection: { color?: string | null; size?: string | null } = {},
  scores: Record<string, Record<string, { image: number; form: number | null }>> | null = null,
) {
  return rankAlternatives(source, products, selection, scores);
}
