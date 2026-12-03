import SiteFrame from "../../components/SiteFrame";
import { getCatalog } from "../../lib/catalog";

const methods = ["신용카드", "실시간 계좌이체", "가상계좌", "간편결제"];

export default function OrderPreview() {
  const catalog = getCatalog();
  return (
    <SiteFrame categories={catalog.categories}>
      <section className="page-intro">
        <p className="eyebrow">ORDER PREVIEW</p>
        <h1>주문 및 결제</h1>
        <p>시험용 화면입니다. 상품 가격은 확정되지 않았으며 실제 주문, 결제, PG 통신은 발생하지 않습니다.</p>
      </section>
      <section className="content">
        <p>미국 오리지널과 국내 상품은 서로 다른 SKU입니다. 국내 판매가, 재고, 라이선스가 확인되기 전에는 구매할 수 없습니다.</p>
        <p>상품금액 미확인</p>
        <p>배송비 미확인</p>
        <p>최종 결제 예정금액 미확인</p>
        <p>배송정보 입력은 개인정보 수집 동의 전이므로 열지 않습니다.</p>
        {methods.map((method) => <p key={method}>{method} · 가맹점 계약 전 비활성</p>)}
        <button type="button" disabled>헥토파이낸셜 결제하기</button>
        <p className="small">결제창 스크립트는 불러오지 않습니다. 카드번호와 CVC는 받지 않습니다.</p>
      </section>
    </SiteFrame>
  );
}
