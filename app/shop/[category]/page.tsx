import { Suspense } from "react";
import { notFound } from "next/navigation";
import CatalogBrowser from "../../../components/CatalogBrowser";
import SiteFrame from "../../../components/SiteFrame";
import { toneForHandle } from "../../../lib/category-tone";
import { getCatalog, toCard } from "../../../lib/catalog";

export function generateStaticParams() {
  return getCatalog().categories.map((category) => ({ category: category.handle }));
}

export default async function CategoryPage({ params }: { params: Promise<{ category: string }> }) {
  const { category } = await params;
  const catalog = getCatalog();
  const current = catalog.categories.find((item) => item.handle === decodeURIComponent(category));
  if (!current) notFound();
  return (
    <SiteFrame categories={catalog.categories} tone={toneForHandle(current.handle)}>
      <Suspense fallback={<p className="content">상품을 준비하고 있습니다.</p>}>
        <CatalogBrowser
          products={catalog.products.map(toCard)}
          categories={catalog.categories}
          rate={catalog.rate.usdKrw}
          initialCategory={current.handle}
          title={current.title}
          banner={current.banner}
        />
      </Suspense>
    </SiteFrame>
  );
}
