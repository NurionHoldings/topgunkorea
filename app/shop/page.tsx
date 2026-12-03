import { Suspense } from "react";
import CatalogBrowser from "../../components/CatalogBrowser";
import SiteFrame from "../../components/SiteFrame";
import { getCatalog, toCard } from "../../lib/catalog";

export default function ShopPage() {
  const catalog = getCatalog();
  return (
    <SiteFrame categories={catalog.categories}>
      <Suspense fallback={<p className="content">상품을 준비하고 있습니다.</p>}>
        <CatalogBrowser products={catalog.products.map(toCard)} categories={catalog.categories} rate={catalog.rate.usdKrw} title="Shop" />
      </Suspense>
    </SiteFrame>
  );
}
