export type UsAvailability = "in_stock" | "sold_out" | "unknown";

export type CatalogVariant = {
  id: number | null;
  sku: string | null;
  title: string | null;
  option1: string | null;
  option2: string | null;
  option3: string | null;
  price: number | null;
  compareAtPrice: number | null;
  available: boolean | null;
};

export type CatalogImage = { sha256: string; list: string; detail: string };

export type CatalogProduct = {
  id: number | null;
  handle: string;
  title: string;
  productType: string | null;
  tags: string[];
  vendor: string | null;
  descriptionHtml: string | null;
  sourceUrl: string;
  checkedAt: string | null;
  currency: "USD";
  price: number | null;
  compareAtPrice: number | null;
  onSale: boolean;
  usAvailability: UsAvailability;
  domesticStock: "미확인";
  options: { name: string; values: string[] }[];
  variants: CatalogVariant[];
  images: CatalogImage[];
  imageStatus: "ready" | "unavailable";
  categories: { handle: string; title: string }[];
};

export type CatalogCategory = {
  handle: string;
  title: string;
  productCount: number;
  banner: string | null;
};

export type CatalogBanner = {
  slot: string;
  role: string;
  alt: string;
  src: string;
  method?: string;
  source?: string;
};

export type Catalog = {
  generatedAt: string;
  productCount: number;
  rate: { usdKrw: number; asOf: string; source: string; publisher?: string; note?: string };
  banners: CatalogBanner[];
  categories: CatalogCategory[];
  products: CatalogProduct[];
};

export type ProductCardData = {
  handle: string;
  title: string;
  price: number | null;
  compareAtPrice: number | null;
  onSale: boolean;
  usAvailability: UsAvailability;
  listImage: string | null;
  categories: string[];
  productType: string | null;
};
