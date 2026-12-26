"use client";

import ArkaonAlternatives from "./ArkaonAlternatives";
import type { Alternative } from "../lib/arkaon";
import { useState } from "react";
import { formatKrw, formatUsd, usStockLabel } from "../lib/format";
import type { CatalogProduct, CatalogVariant } from "../lib/types";

function optionValue(variant: CatalogVariant, index: number) {
  return [variant.option1, variant.option2, variant.option3][index] || null;
}

function plainText(value: string) {
  return value
    .replace(/<br\s*\/?>/gi, " ")
    .replace(/<[^>]+>/g, "")
    .replace(/&nbsp;|&#160;/gi, " ")
    .replace(/&amp;/gi, "&")
    .replace(/&quot;/gi, "\"")
    .replace(/&#39;|&apos;/gi, "'")
    .replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">")
    .replace(/\u00a0/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function descriptionBlocks(html: string) {
  const texts = [...html.matchAll(/<p[^>]*>([\s\S]*?)<\/p>/gi)].map((match) => plainText(match[1])).filter(Boolean);
  const source = texts.length ? texts : [plainText(html)].filter(Boolean);
  const blocks: Array<{ type: "p"; text: string } | { type: "h"; text: string } | { type: "list"; items: string[] }> = [];
  let list: string[] | null = null;
  const flush = () => {
    if (list?.length) blocks.push({ type: "list", items: list });
    list = null;
  };
  for (const text of source) {
    if (text.endsWith(":") && text.length <= 48) {
      flush();
      blocks.push({ type: "h", text });
      list = [];
      continue;
    }
    if (list && text.length <= 140) {
      list.push(text);
      continue;
    }
    flush();
    blocks.push({ type: "p", text });
  }
  flush();
  return blocks;
}

export default function ProductView({ product, rate, recommendations }: { product: CatalogProduct; rate: number; recommendations: Alternative[] }) {
  const [imageIndex, setImageIndex] = useState(0);
  const [zoom, setZoom] = useState(false);
  const [selected, setSelected] = useState<string[]>(() => {
    const first = product.variants.find((variant) => variant.available) || product.variants[0];
    return first ? [first.option1, first.option2, first.option3].slice(0, product.options.length).map((value) => value || "") : [];
  });

  const matched = product.variants.find((item) => product.options.every((_, index) => optionValue(item, index) === selected[index]));
  const price = matched?.price ?? product.price;
  const compareAt = matched && matched.compareAtPrice != null && price != null && matched.compareAtPrice > price
    ? matched.compareAtPrice
    : !matched && product.onSale
      ? product.compareAtPrice
      : null;
  const image = product.images[imageIndex] || product.images[0];
  const skus = [...new Set(product.variants.map((item) => item.sku).filter((sku): sku is string => Boolean(sku)))];
  const availability = matched
    ? usStockLabel(matched.available == null ? "unknown" : matched.available ? "in_stock" : "sold_out")
    : usStockLabel(product.usAvailability);

  return (
    <article className="detail">
      <div className="gallery">
        {image ? (
          <button type="button" className="zoom-open" onClick={() => setZoom(true)}>
            <img src={image.detail} alt={product.title} />
            <span>확대</span>
          </button>
        ) : (
          <div className="art" role="status">원본 이미지 확보 대기</div>
        )}
        {product.images.length > 1 ? (
          <div className="thumbs">
            {product.images.map((item, index) => (
              <button type="button" key={item.sha256} className={index === imageIndex ? "on" : ""} onClick={() => setImageIndex(index)}>
                <img src={item.list} alt="" />
              </button>
            ))}
          </div>
        ) : null}
      </div>
      <div className="buybox">
        <p className="eyebrow">{(product.categories.slice(0, 3).map((category) => category.title).join(" · ") || product.productType || "TOP GUN")}</p>
        <h1>{product.title}</h1>
        {price != null ? (
          <p className="price-line detail-price">
            {compareAt != null ? <s>{formatUsd(compareAt)}</s> : null}
            <strong>{formatUsd(price)}</strong>
            <span>약 {formatKrw(price, rate)}</span>
          </p>
        ) : <p>가격 미확인</p>}
        <p className="small">미국 본사 표시가격과 원화 참고 환산가격입니다. 국내 결제금액이 아닙니다.</p>
        {product.options.map((option, index) => (
          <fieldset key={option.name}>
            <legend>{option.name}</legend>
            <div className="choices">
              {option.values.map((value) => (
                <button
                  type="button"
                  key={value}
                  className={selected[index] === value ? "on" : ""}
                  aria-pressed={selected[index] === value}
                  onClick={() => {
                    const next = [...selected];
                    next[index] = value;
                    setSelected(next);
                  }}
                >
                  {value}
                </button>
              ))}
            </div>
          </fieldset>
        ))}
        <p>{availability}</p>
        <p>국내 재고 미확인</p>
        <section className="license-note" aria-label="국내 라이선스 대응 상품">
          <p>USA ORIGINAL</p>
          <p>이 상품은 미국 본사 오리지널입니다. 공급 방식은 미확정이며, 제조국은 상품별로 확인되지 않았습니다.</p>
          <p>승인된 국내 라이선스 대응 상품이 없습니다.</p>
          <p className="small">미국 본사 이미지는 국내 생산 상품의 사진으로 사용하지 않습니다. 대응 상품이 승인되면 오리지널 재고와 관계없이 가격, 배송, 제조국, 소재를 비교해 고객이 선택합니다.</p>
        </section>
        <p className="warning">주문 및 결제 기능은 제공하지 않습니다.</p>
        <ArkaonAlternatives
          product={product}
          items={recommendations}
          rate={rate}
          unavailable={matched ? matched.available === false : product.usAvailability === "sold_out"}
          selection={{
            color: product.options.findIndex((option) => option.name === "Color") >= 0 ? selected[product.options.findIndex((option) => option.name === "Color")] || null : null,
            size: product.options.findIndex((option) => option.name === "Size") >= 0 ? selected[product.options.findIndex((option) => option.name === "Size")] || null : null,
          }}
        />
        <dl className="facts">
          {product.id != null ? <><dt>본사 상품 ID</dt><dd>{product.id}</dd></> : null}
          {skus.length ? <><dt>SKU</dt><dd>{skus.join(", ")}</dd></> : null}
          {product.productType ? <><dt>본사 유형</dt><dd>{product.productType}</dd></> : null}
          <dt>가격 확인</dt><dd>{product.checkedAt || "미확인"}</dd>
        </dl>
        <p className="small"><a href={product.sourceUrl}>상품 출처: TOP GUN USA</a></p>
      </div>
      {product.descriptionHtml ? (
        <div className="description">
          {descriptionBlocks(product.descriptionHtml).map((block, index) => {
            if (block.type === "h") return <h2 key={index}>{block.text}</h2>;
            if (block.type === "list") return <ul key={index}>{block.items.map((item) => <li key={item}>{item}</li>)}</ul>;
            return <p key={index}>{block.text}</p>;
          })}
        </div>
      ) : (
        <p className="description">미국 본사 상세설명이 확인되지 않았습니다.</p>
      )}
      {zoom && image ? (
        <div className="lightbox" role="dialog" aria-modal="true" aria-label="이미지 확대" onClick={() => setZoom(false)}>
          <button type="button" onClick={() => setZoom(false)}>닫기</button>
          <img src={image.detail} alt={product.title} />
        </div>
      ) : null}
    </article>
  );
}
