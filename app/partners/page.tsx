import Link from "next/link";
import SiteFrame from "../../components/SiteFrame";
import { distributionRoles } from "../../lib/access";
import { getCatalog } from "../../lib/catalog";

export default function Partners() {
  const catalog = getCatalog();
  return (
    <SiteFrame categories={catalog.categories}>
      <section className="page-intro">
        <p className="eyebrow">DISTRIBUTION</p>
        <h1>국내 유통 조직</h1>
        <p>권한은 역할별로 나뉘고, 승인된 조직은 아직 없습니다.</p>
      </section>
      <section className="content">
        <div className="role-grid">
          {distributionRoles.map((role) => (
            <article key={role.id}>
              <p className="eyebrow">{role.code}</p>
              <h3>{role.name}</h3>
              <p>{role.holder}</p>
              <p>{role.sees}</p>
              <p>{role.changes}</p>
            </article>
          ))}
        </div>
        <p className="small">계약, 공급조건, 수수료, 정산은 운영자 승인 전 확정하지 않습니다. 신청과 결제 기능은 없습니다.</p>
        <p><Link className="text-link" href="/admin/">운영 구조 보기</Link></p>
      </section>
    </SiteFrame>
  );
}
