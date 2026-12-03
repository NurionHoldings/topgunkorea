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
        <p>아세아홀딩스 통합 운영 화면입니다. 서버 주소를 입력해 로그인한 운영자의 변경만 저장되며, 미리보기에는 API 주소가 들어 있지 않습니다. 라이선스 권한, 생산 지시, 라벨 적용, 결제는 확정 전에 실행되지 않습니다.</p>
      </section>
      <AdminConsole products={products} categories={catalog.categories} rate={catalog.rate} generatedAt={catalog.generatedAt} />
    </SiteFrame>
  );
}
