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
    fetch("/arkaon-index.json", { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error("index");
        return response.json();
      })
      .then((index) => setShown(alternatives(product, Array.isArray(index) ? index : index.products, selection)))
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
    <section className="arkaon-assist" aria-label="추천 상품">
      <p className="eyebrow">YOU MAY ALSO LIKE</p>
      <h2>{unavailable ? "다른 스타일도 둘러보세요" : "함께 둘러보면 좋은 상품"}</h2>
      <p>취향에 맞는 다양한 스타일을 만나보세요.</p>
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "추천 닫기" : "추천 상품 보기"}</button>
      {open ? (
        <div className="arkaon-grid">
          {shown.length ? shown.map((item) => (
            <article key={item.handle}>
              <Link href={`/products/${item.handle}/`} onClick={() => remember(item.handle)}>
                {item.listImage ? <img src={item.listImage} alt={item.title} loading="lazy" /> : null}
                <h3>{item.title}</h3>
              </Link>
              <p>{item.price !== null ? `${formatUsd(item.price)} · 약 ${formatKrw(item.price, rate)}` : "가격 미확인"}</p>
              <p>{item.purchasable ? "국내 판매 가능" : "국내 구매 불가 · 재고 미확인"}</p>
              <Link href={`/products/${item.handle}/`} onClick={() => remember(item.handle)}>상품 살펴보기</Link>
            </article>
          )) : <p>현재 추천할 상품이 없습니다.</p>}
        </div>
      ) : null}
      <p className="small">현재 온라인 주문 및 결제는 이용하실 수 없습니다.</p>
    </section>
  );
}
