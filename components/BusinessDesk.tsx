"use client";

import { useMemo, useState } from "react";
import review from "../data/type-review-v2.json";

type ReviewRow = {
  productId: string;
  title?: string;
  image?: string;
  status: string;
  candidates: { name: string; sources?: string[] }[];
  imageFamilies?: string[];
  attributes?: { material?: string[]; color?: string[]; decoration?: string[] };
  reasons: string[];
};

const rows = review.rows as ReviewRow[];
const checks = ["국내 의류 사진", "라이선스 계약", "미국 상품 공급조건", "국내 생산업체 정보", "국내 유통조직 정보", "판매 및 재고 정책"];
const empty = { importUnits: "", domesticUnits: "", importUnitCost: "", domesticUnitCost: "", importPrice: "", domesticPrice: "" };

export default function BusinessDesk({ apiBase, token, onNotice }: { apiBase: string; token: string | null; onNotice: (message: string) => void }) {
  const [ready, setReady] = useState<boolean[]>(checks.map(() => false));
  const [form, setForm] = useState(empty);
  const [virtual, setVirtual] = useState(false);
  const groups = useMemo(() => {
    const map = new Map<string, ReviewRow[]>();
    for (const row of rows) {
      const key = row.status === "unclassified" ? "분류 불가" : (row.candidates[0]?.name || "기타");
      map.set(key, [...(map.get(key) || []), row]);
    }
    return [...map.entries()].sort((left, right) => right[1].filter((item) => item.status !== "confirmed").length - left[1].filter((item) => item.status !== "confirmed").length);
  }, []);
  const [group, setGroup] = useState(groups[0]?.[0] || "기타");
  const visible = groups.find(([name]) => name === group)?.[1] || [];
  const complete = Object.values(form).every((value) => value.trim() !== "" && Number.isInteger(Number(value)) && Number(value) >= 0);
  const numbers = Object.fromEntries(Object.entries(form).map(([key, value]) => [key, Number(value)]));
  const mixed = complete ? numbers.importUnits * numbers.importUnitCost + numbers.domesticUnits * numbers.domesticUnitCost : null;
  const allImport = complete ? (numbers.importUnits + numbers.domesticUnits) * numbers.importUnitCost : null;
  const revenue = complete ? numbers.importUnits * numbers.importPrice + numbers.domesticUnits * numbers.domesticPrice : null;

  async function decide(productId: string, decision: string) {
    if (!apiBase.trim() || !token) {
      onNotice("서버 세션이 없으면 검토를 저장하지 않습니다. 추천 엔진은 바꾸지 않습니다.");
      return;
    }
    const response = await fetch(`${apiBase.replace(/\/$/, "")}/api/studio/type-decisions`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify({ productId, decision, note: "운영자 검토" }),
    });
    const payload = await response.json().catch(() => ({}));
    onNotice(response.ok ? "검토만 기록했습니다. 추천 엔진은 바꾸지 않습니다." : payload.detail || "검토를 저장하지 못했습니다.");
  }

  return (
    <div className="facts wide">
      <p>분류체계 V2 · 확정 {review.counts.confirmed} · 검토 필요 {review.counts.needs_review} · 분류 불가 {review.counts.unclassified}. 정확도는 표시하지 않습니다.</p>
      <p>미국 본사 메뉴와 49개 컬렉션은 바꾸지 않습니다. 추천 엔진은 승인 전에 바꾸지 않습니다.</p>
      <label>유사 상품 그룹
        <select value={group} onChange={(event) => setGroup(event.target.value)}>
          {groups.map(([name, items]) => <option key={name} value={name}>{name} · {items.length}</option>)}
        </select>
      </label>
      <div className="review-board">
        {visible.map((item) => (
          <p key={item.productId}>
            {item.image ? <img src={item.image} alt="" /> : null}
            <span>{item.status} · {item.title || item.productId} · {item.candidates.map((candidate) => `${candidate.name}(${(candidate.sources || []).join("/")})`).join(", ") || "기타"} · 사진 {item.imageFamilies?.join(", ") || "미확인"} · {item.reasons[0]}</span>
            <button type="button" onClick={() => decide(item.productId, "approve")}>승인</button>
            <button type="button" onClick={() => decide(item.productId, "edit")}>수정</button>
            <button type="button" onClick={() => decide(item.productId, "hold")}>보류</button>
            <button type="button" onClick={() => decide(item.productId, "reject")}>거절</button>
          </p>
        ))}
      </div>
      <p>운영 준비 {ready.filter(Boolean).length}/6. 체크는 계약 승인이나 자료 등록이 아닙니다.</p>
      {checks.map((label, index) => (
        <label key={label}><input type="checkbox" checked={ready[index]} onChange={() => setReady((current) => current.map((value, item) => item === index ? !value : value))} />{label}</label>
      ))}
      <p>가상 사업계획 계산용. 회사 원가와 실적이 아닙니다. 값이 비어 있으면 미확인입니다.</p>
      {Object.entries(form).map(([key, value]) => (
        <label key={key}>{key}<input value={value} onChange={(event) => { setVirtual(false); setForm((current) => ({ ...current, [key]: event.target.value })); }} /></label>
      ))}
      <button type="button" onClick={() => { setVirtual(true); setForm({ importUnits: "200", domesticUnits: "800", importUnitCost: "120000", domesticUnitCost: "55000", importPrice: "289000", domesticPrice: "189000" }); }}>가상 예시</button>
      {mixed == null || allImport == null || revenue == null ? <p>계산 결과 미확인</p> : (
        <p>{virtual ? "가상 예시입니다. 실제 수익 예측이 아닙니다." : "입력값 계산입니다. 회사 확정 실적이 아닙니다."} 확보 원가 {mixed.toLocaleString("ko-KR")}원 · 절감 { (allImport - mixed).toLocaleString("ko-KR") }원 · 매출총이익 {(revenue - mixed).toLocaleString("ko-KR")}원. 로열티, 관세, 물류, 반품, 인건비는 빠졌습니다.</p>
      )}
    </div>
  );
}
