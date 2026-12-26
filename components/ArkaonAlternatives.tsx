"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { alternatives, type Alternative } from "../lib/arkaon";
import { formatKrw, formatUsd } from "../lib/format";
import type { CatalogProduct } from "../lib/types";

export default function ArkaonAlternatives({
  product,
  items,
  rate,
  unavailable,
  selection,
}: {
  product: CatalogProduct;
  items: Alternative[];
  rate: number;
  unavailable: boolean;
  selection: { color: string | null; size: string | null };
}) {
  const [open, setOpen] = useState(false);
  const [shown, setShown] = useState(items);

  useEffect(() => {
    const controller = new AbortController();
    fetch("/arkaon-public.json", { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error("index");
        return response.json();
      })
      .then((index) => setShown(alternatives(product, Array.isArray(index) ? index : index.products, selection, index.scores || null)))
      .catch((error: { name?: string }) => {
        if (error?.name === "AbortError") return;
        setShown(items);
      });
    return () => controller.abort();
  }, [product, items, selection.color, selection.size]);

  function remember(target: string) {
    try {
      const key = "arkaon-events";
      const prior = JSON.parse(sessionStorage.getItem(key) || "[]");
      const next = [...prior, { type: "recommendation-open", source: product.handle, target, at: new Date().toISOString(), applied: false }];
      sessionStorage.setItem(key, JSON.stringify(next.slice(-20)));
    } catch {
      /* 기록 실패가 상품 이동을 막지 않는다. */
    }
  }

  return (
    <section className="arkaon-assist" aria-label="아르카온 상품 추천">
      <p className="eyebrow">ARKAON · SHOPPING ASSISTANT</p>
      <h2>{unavailable ? "선택하신 옵션의 본사 판매 상태를 확인해 주세요" : "비슷한 상품도 찾아보세요"}</h2>
      <p>
        유사상품은 저장된 사진의 해시 유사도 75% 이상을 1차로 최대 4개까지 고릅니다. 75%는 사진 해시 기준이며 상품 디자인의 유사 확률은 아닙니다.
        상품 형태 점수는 따로 보여 주며, 독립 평가 전에는 추천 순서를 바꾸지 않습니다. 사이즈, 색상, 가격, 소재는 그다음 기준입니다.
        95% 이상이어도 동일 상품이거나 디자인 사용권이 있음을 뜻하지 않습니다.
        국내 공급은 수입 완제품, 라이선스 자체생산, 라벨 부착을 구분할 수 있으나 지금은 미확정입니다.
        국내 재고 미확인 상품은 구매 가능 상품이 아닙니다. 고객 동의 없이 주문 상품을 바꾸지 않습니다.
      </p>
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "추천 닫기" : "아르카온 유사상품 추천"}</button>
      {open ? (
        <div className="arkaon-grid">
          {shown.length ? shown.map((item) => (
            <article key={item.handle}>
              <Link href={`/products/${item.handle}/`} onClick={() => remember(item.handle)}>
                {item.listImage ? <span className="photo"><img src={item.listImage} alt={item.title} loading="lazy" /></span> : null}
                <h3>{item.title}</h3>
              </Link>
              <p>사진 해시 {Math.round(item.imageSimilarity * 100)}% · 상품 형태 {item.productSimilarity == null ? "미계산" : `${Math.round(item.productSimilarity * 100)}%`} · {item.band === "same-design-candidate" ? "매우 유사한 디자인 후보" : item.band === "priority" ? "우선 추천 후보" : "일반 유사상품 후보"} · {item.reason}</p>
              <p>유형 {item.parts.design} · 사이즈 {item.parts.size} · 색상 {item.parts.color} · 가격 {item.parts.price} · 소재 {item.parts.material}</p>
              <p>{item.price !== null ? `${formatUsd(item.price)} · 약 ${formatKrw(item.price, rate)}` : "가격 미확인"}</p>
              <p>{item.purchasable ? "국내 판매 승인과 재고가 확인되었습니다." : "국내 재고 미확인 · 구매 가능 상품이 아닙니다"}</p>
              <Link href={`/products/${item.handle}/`} onClick={() => remember(item.handle)}>상품 살펴보기</Link>
            </article>
          )) : <p>현재 조건에 맞는 추천 후보가 없습니다.</p>}
        </div>
      ) : null}
      <p className="small">주문·결제는 운영 승인 및 실제 재고 확인 후 제공됩니다. 추천 기록은 가격, 재고, 결제금액을 바꾸지 않습니다.</p>
    </section>
  );
}
