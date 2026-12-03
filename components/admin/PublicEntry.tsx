import SiteFrame from "../SiteFrame";
import { getCatalog } from "../../lib/catalog";

export default function PublicEntry() {
  const catalog = getCatalog();
  return (
    <SiteFrame categories={catalog.categories}>
      <section className="page-intro">
        <p className="eyebrow">PRIVATE</p>
        <h1>관리자 화면은 공개 홈페이지에 없습니다</h1>
        <p>상품 분류 검토, 수익 계산, 결제 준비는 인증된 운영 서버에서만 제공합니다. 이 페이지에는 내부 자료를 넣지 않습니다.</p>
      </section>
    </SiteFrame>
  );
}
