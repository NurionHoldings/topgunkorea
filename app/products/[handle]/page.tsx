import { readFileSync } from "node:fs";
import { alternatives, defaultSelection } from "../../../lib/arkaon";
import CategoryField from "../../../components/CategoryField";
import { toneForHandles } from "../../../lib/category-tone";
import { notFound } from "next/navigation";
import ProductView from "../../../components/ProductView";
import SiteFrame from "../../../components/SiteFrame";
import { getCatalog, getProduct } from "../../../lib/catalog";
import type { CatalogProduct } from "../../../lib/types";

function recommendationSource(products: CatalogProduct[]) {
  try {
    const parsed = JSON.parse(readFileSync("public/arkaon-public.json", "utf8"));
    return {
      products: (Array.isArray(parsed) ? parsed : parsed.products) as CatalogProduct[],
      scores: parsed.scores || null,
    };
  } catch {
    return { products, scores: null };
  }
}

export function generateStaticParams() {
  return getCatalog().products.map((product) => ({ handle: product.handle }));
}

export async function generateMetadata({ params }: { params: Promise<{ handle: string }> }) {
  const { handle } = await params;
  const product = getProduct(handle);
  return { title: product ? `${product.title} | TOP GUN KOREA` : "TOP GUN KOREA" };
}

export default async function ProductPage({ params }: { params: Promise<{ handle: string }> }) {
  const { handle } = await params;
  const catalog = getCatalog();
  const product = getProduct(handle);
  if (!product) notFound();
  const recommendations = recommendationSource(catalog.products);
  const tone = toneForHandles(product.categories.map((category) => category.handle));
  return (
    <SiteFrame categories={catalog.categories} tone={tone}>
      <CategoryField tone={tone} />
      <section className="content">
        <p className="small">환율 기준 {catalog.rate.asOf}, USD 1 = KRW {catalog.rate.usdKrw.toLocaleString("ko-KR")} ({catalog.rate.source}{catalog.rate.publisher ? ` · ${catalog.rate.publisher}` : ""}). IMF 대표환율은 적용하지 않았습니다.</p>
        <ProductView product={product} rate={catalog.rate.usdKrw} recommendations={alternatives(product, recommendations.products, defaultSelection(product), recommendations.scores)} />
      </section>
    </SiteFrame>
  );
}
