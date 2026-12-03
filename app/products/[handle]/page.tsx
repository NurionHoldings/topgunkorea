import { notFound } from "next/navigation";
import ProductView from "../../../components/ProductView";
import SiteFrame from "../../../components/SiteFrame";
import { getCatalog, getProduct } from "../../../lib/catalog";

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
  return (
    <SiteFrame categories={catalog.categories}>
      <section className="content">
        <p className="small">환율 기준 {catalog.rate.asOf}, USD 1 = KRW {catalog.rate.usdKrw.toLocaleString("ko-KR")} ({catalog.rate.source})</p>
        <ProductView product={product} rate={catalog.rate.usdKrw} />
      </section>
    </SiteFrame>
  );
}
