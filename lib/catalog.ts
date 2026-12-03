import catalogJson from "../data/catalog.json";
import type { Catalog, CatalogProduct, ProductCardData } from "./types";

export function getCatalog(): Catalog {
  return catalogJson as Catalog;
}

export function getProduct(handle: string): CatalogProduct | undefined {
  const decoded = decodeURIComponent(handle);
  return getCatalog().products.find((product) => product.handle === decoded);
}

export function toCard(product: CatalogProduct): ProductCardData {
  return {
    handle: product.handle,
    title: product.title,
    price: product.price,
    compareAtPrice: product.compareAtPrice,
    onSale: product.onSale,
    usAvailability: product.usAvailability,
    listImage: product.images[0]?.list ?? null,
    categories: product.categories.map((category) => category.handle),
    productType: product.productType,
  };
}

export function productPath(handle: string) {
  return `/products/${handle}/`;
}

const primaryCategories = ["new-arrivals", "men", "women", "kids", "heritage", "accessories", "outlet"];

export function featuredCategories(categories: Catalog["categories"]) {
  const featured = primaryCategories
    .map((handle) => categories.find((category) => category.handle === handle && category.productCount > 0))
    .filter((category): category is Catalog["categories"][number] => Boolean(category));
  return featured.length ? featured : categories.filter((category) => category.productCount > 0).slice(0, 8);
}
