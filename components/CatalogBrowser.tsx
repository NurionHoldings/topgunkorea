"use client";

import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import { toneForHandle } from "../lib/category-tone";
import ProductCard from "./ProductCard";
import type { CatalogCategory, ProductCardData } from "../lib/types";

export default function CatalogBrowser({
  products,
  categories,
  rate,
  initialCategory = "",
  title = "전체 상품",
  banner = null,
}: {
  products: ProductCardData[];
  categories: CatalogCategory[];
  rate: number;
  initialCategory?: string;
  title?: string;
  banner?: string | null;
}) {
  const params = useSearchParams();
  const [query, setQuery] = useState(params.get("q") || "");
  const [category, setCategory] = useState(initialCategory || params.get("category") || "");
  const [min, setMin] = useState("");
  const [max, setMax] = useState("");
  const [sort, setSort] = useState("catalog");
  const [stock, setStock] = useState(params.get("stock") || "");

  useEffect(() => {
    const root = document.querySelector<HTMLElement>(".site");
    if (!root) return;
    const next = toneForHandle(category);
    if (next) root.dataset.tone = next;
    else delete root.dataset.tone;
  }, [category]);

  const visible = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const minPrice = min === "" ? null : Number(min);
    const maxPrice = max === "" ? null : Number(max);
    const filtered = products.filter((product) => {
      if (category && !product.categories.includes(category)) return false;
      if (needle && !product.title.toLowerCase().includes(needle)) return false;
      if (minPrice != null && (product.price == null || product.price < minPrice)) return false;
      if (maxPrice != null && (product.price == null || product.price > maxPrice)) return false;
      if (stock === "in_stock" && product.usAvailability !== "in_stock") return false;
      if (stock === "sold_out" && product.usAvailability !== "sold_out") return false;
      return true;
    });
    const sorted = [...filtered];
    if (sort === "price-asc") sorted.sort((a, b) => (a.price ?? Number.POSITIVE_INFINITY) - (b.price ?? Number.POSITIVE_INFINITY));
    if (sort === "price-desc") sorted.sort((a, b) => (b.price ?? -1) - (a.price ?? -1));
    if (sort === "name") sorted.sort((a, b) => a.title.localeCompare(b.title));
    return sorted;
  }, [products, query, category, min, max, sort, stock]);

  return (
    <section className="content shop-page">
      {banner ? (
        <div className="collection-hero">
          <img src={banner} alt="" />
          <div>
            <p className="eyebrow">COLLECTION</p>
            <h1>{title}</h1>
          </div>
        </div>
      ) : (
        <div className="edit-head">
          <p className="eyebrow">THE COLLECTION</p>
          <h1>{title}</h1>
        </div>
      )}
      <form className="filters" onSubmit={(event) => event.preventDefault()}>
        <label>검색<input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="상품명" /></label>
        <label>분류
          <select value={category} onChange={(event) => setCategory(event.target.value)}>
            <option value="">전체</option>
            {categories.map((item) => <option key={item.handle} value={item.handle}>{item.title}</option>)}
          </select>
        </label>
        <label>최저 US$<input inputMode="decimal" value={min} onChange={(event) => setMin(event.target.value)} /></label>
        <label>최고 US$<input inputMode="decimal" value={max} onChange={(event) => setMax(event.target.value)} /></label>
        <label>정렬
          <select value={sort} onChange={(event) => setSort(event.target.value)}>
            <option value="catalog">기본순</option>
            <option value="price-asc">가격 낮은순</option>
            <option value="price-desc">가격 높은순</option>
            <option value="name">이름순</option>
          </select>
        </label>
        <label>미국 본사 재고
          <select value={stock} onChange={(event) => setStock(event.target.value)}>
            <option value="">전체</option>
            <option value="in_stock">판매 중</option>
            <option value="sold_out">품절</option>
          </select>
        </label>
      </form>
      <p className="small">{visible.length}개 상품 · 국내 재고는 확인되지 않았습니다. 주문 및 결제 미제공.</p>
      {visible.length ? (
        <div className="shop-grid">
          {visible.map((product) => <ProductCard key={product.handle} product={product} rate={rate} from={category} />)}
        </div>
      ) : (
        <p className="warning">조건에 맞는 상품이 없습니다.</p>
      )}
    </section>
  );
}
