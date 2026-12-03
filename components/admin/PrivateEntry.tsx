import AdminConsole from "../AdminConsole";
import SiteFrame from "../SiteFrame";
import { getCatalog } from "../../lib/catalog";

export default function PrivateEntry() {
  const catalog = getCatalog();
  const products = catalog.products.map((product) => ({
    handle: product.handle,
    title: product.title,
    price: product.price,
    compareAtPrice: product.compareAtPrice,
    onSale: product.onSale,
    usAvailability: product.usAvailability,
    imageStatus: product.imageStatus,
    checkedAt: product.checkedAt,
    categories: product.categories.map((category) => category.title).join(", "),
  }));
  return (
    <SiteFrame categories={catalog.categories}>
      <section className="page-intro">
        <p className="eyebrow">OPERATIONS</p>
        <h1>통합 운영</h1>
        <p>승인된 운영 서버에 로그인한 변경만 저장됩니다. 서버 주소는 빌드에 지정된 값만 사용합니다. 라이선스, 생산, 라벨, 결제는 확정 전에 실행되지 않습니다.</p>
      </section>
      <AdminConsole products={products} categories={catalog.categories} rate={catalog.rate} generatedAt={catalog.generatedAt} />
    </SiteFrame>
  );
}
