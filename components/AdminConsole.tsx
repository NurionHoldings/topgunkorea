"use client";

import { useState } from "react";
import { distributionRoles, requestMutation, type Permission, type RoleId } from "../lib/access";
import { formatKrw, formatUsd, usStockLabel } from "../lib/format";

type ProductRow = {
  handle: string;
  title: string;
  price: number | null;
  compareAtPrice: number | null;
  onSale: boolean;
  usAvailability: "in_stock" | "sold_out" | "unknown";
  imageStatus: string;
  checkedAt: string | null;
  categories: string;
};

type AuditLine = { at: string; role: string; action: string; result: string; reason: string };

const actions: { label: string; permission: Permission; name: string }[] = [
  { label: "국내 판매 승인", permission: "sale.approve", name: "국내 판매 승인" },
  { label: "국내 재고 수정", permission: "inventory.write", name: "국내 재고 수정" },
  { label: "환율 변경", permission: "rate.write", name: "적용 환율 변경" },
  { label: "조직 승인", permission: "org.approve", name: "유통조직 승인" },
];

export default function AdminConsole({
  products,
  categories,
  rate,
  generatedAt,
}: {
  products: ProductRow[];
  categories: { handle: string; title: string; productCount: number }[];
  rate: { usdKrw: number; asOf: string; source: string; note?: string };
  generatedAt: string;
}) {
  const [role, setRole] = useState<RoleId>("operator");
  const [panel, setPanel] = useState("products");
  const [query, setQuery] = useState("");
  const [notice, setNotice] = useState("변경 기능은 서버 인증 전에는 저장되지 않습니다.");
  const [audit, setAudit] = useState<AuditLine[]>([{
    at: generatedAt,
    role: "system",
    action: "화면 열람",
    result: "읽기",
    reason: "정적 미리보기입니다. 서버에 남은 감사기록은 없습니다.",
  }]);
  const current = distributionRoles.find((item) => item.id === role) || distributionRoles[0];
  const visible = products.filter((product) => product.title.toLowerCase().includes(query.trim().toLowerCase()));
  const priced = products.filter((product) => product.price != null);
  const onSale = products.filter((product) => product.onSale);

  function act(action: string, permission: Permission) {
    const result = requestMutation(role, action, permission);
    setNotice(result.reason);
    setAudit((lines) => [{ at: result.at, role: result.role, action: result.action, result: "거부", reason: result.reason }, ...lines]);
    setPanel("audit");
  }

  return (
    <section className="content console">
      <div className="warning">운영자 로그인과 실제 저장 기능이 아닙니다. 계약, 공급조건, 재고 수량은 승인 전 확정하지 않습니다.</div>
      <div className="console-bar">
        <label>권한 미리보기
          <select value={role} onChange={(event) => setRole(event.target.value as RoleId)}>
            {distributionRoles.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select>
        </label>
        <p>{current.holder} · {current.sees}</p>
      </div>
      <div className="tabs">
        {[
          ["products", "상품"],
          ["collections", "컬렉션"],
          ["prices", "가격·환율"],
          ["orgs", "유통조직"],
          ["audit", "감사기록"],
        ].map(([id, label]) => (
          <button type="button" key={id} className={panel === id ? "on" : ""} onClick={() => setPanel(id)}>{label}</button>
        ))}
      </div>
      <p className="notice">{notice}</p>

      {panel === "products" ? (
        <>
          <label className="finder">상품명<input value={query} onChange={(event) => setQuery(event.target.value)} /></label>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>상품</th><th>미국 본사 가격</th><th>원화 참고</th><th>미국 본사</th><th>국내 재고</th><th>국내 판매</th><th>이미지</th><th>가격 확인</th>
                </tr>
              </thead>
              <tbody>
                {visible.map((product) => (
                  <tr key={product.handle}>
                    <td>{product.title}<small>{product.categories}</small></td>
                    <td>
                      {product.onSale && product.compareAtPrice != null ? <s>{formatUsd(product.compareAtPrice)}</s> : null}
                      {product.price != null ? <strong> {formatUsd(product.price)}</strong> : "미확인"}
                    </td>
                    <td>{product.price != null ? formatKrw(product.price, rate.usdKrw) : "—"}</td>
                    <td>{usStockLabel(product.usAvailability)}</td>
                    <td>미확인</td>
                    <td>미승인</td>
                    <td>{product.imageStatus === "ready" ? "연결됨" : "없음"}</td>
                    <td>{product.checkedAt || "미확인"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : null}

      {panel === "collections" ? (
        <div className="table-wrap">
          <table>
            <thead><tr><th>컬렉션</th><th>상품 수</th><th>국내 진열</th></tr></thead>
            <tbody>
              {categories.map((category) => (
                <tr key={category.handle}>
                  <td>{category.title}<small>{category.handle}</small></td>
                  <td>{category.productCount}</td>
                  <td>미리보기</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      {panel === "prices" ? (
        <div className="facts wide">
          <p>확인된 가격 {priced.length}개 · 할인 표시 {onSale.length}개 · 가격 이력은 {generatedAt} 수집본 1건입니다.</p>
          <p>적용 환율 USD 1 = KRW {rate.usdKrw.toLocaleString("ko-KR")} · 기준일 {rate.asOf}</p>
          <p>{rate.source}</p>
          {rate.note ? <p>{rate.note}</p> : null}
          <p>원화는 Math.round(달러 × {rate.usdKrw}) 로 표시하며 저장된 결제금액이 아닙니다.</p>
          {priced[0] ? <p>예: {priced[0].title} {formatUsd(priced[0].price || 0)} → {formatKrw(priced[0].price || 0, rate.usdKrw)}</p> : null}
        </div>
      ) : null}

      {panel === "orgs" ? (
        <div className="role-grid">
          {distributionRoles.map((item) => (
            <article key={item.id}>
              <p className="eyebrow">{item.code}</p>
              <h3>{item.name}</h3>
              <p>{item.holder}</p>
              <p>{item.sees}</p>
              <p>{item.changes}</p>
            </article>
          ))}
          <article>
            <p className="eyebrow">CONTRACT</p>
            <h3>계약·공급조건</h3>
            <p>승인된 조직 0곳</p>
            <p>계약 조건은 운영자 승인 전 확정하지 않습니다.</p>
          </article>
        </div>
      ) : null}

      {panel === "audit" ? (
        <div className="table-wrap">
          <table>
            <thead><tr><th>시각</th><th>역할</th><th>작업</th><th>결과</th><th>사유</th></tr></thead>
            <tbody>
              {audit.map((line, index) => (
                <tr key={`${line.at}-${index}`}>
                  <td>{line.at}</td><td>{line.role}</td><td>{line.action}</td><td>{line.result}</td><td>{line.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      <div className="actions">
        {actions.filter((action) => current.permissions.includes(action.permission)).map((action) => (
          <button type="button" key={action.permission} onClick={() => act(action.name, action.permission)}>{action.label}</button>
        ))}
      </div>
    </section>
  );
}
