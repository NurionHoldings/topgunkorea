import AdminConsole from "../../components/AdminConsole";
import SiteFrame from "../../components/SiteFrame";
import { getCatalog } from "../../lib/catalog";

export default function Admin() {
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
        <p className="eyebrow">OPERATIONS PREVIEW</p>
        <h1>통합 운영</h1>
        <p>아세아홀딩스 통합 운영 화면입니다. 로그인한 운영자의 변경만 서버에 저장됩니다.</p>
      </section>
      <AdminConsole products={products} categories={catalog.categories} rate={catalog.rate} generatedAt={catalog.generatedAt} />
    </SiteFrame>
  );
}
