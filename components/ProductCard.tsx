import Link from "next/link";
import { productPath } from "../lib/catalog";
import { formatKrw, formatUsd } from "../lib/format";
import type { ProductCardData } from "../lib/types";

export default function ProductCard({ product, rate }: { product: ProductCardData; rate: number }) {
  return (
    <article className="product shop-card">
      <Link href={productPath(product.handle)}>
        <span className="shot">
          {product.usAvailability === "sold_out" ? <em className="flag">미국 본사 품절</em> : null}
          {product.listImage ? (
            <img src={product.listImage} alt={product.title} />
          ) : (
            <span className="art" role="status">원본 이미지 확보 대기</span>
          )}
        </span>
        <h3>{product.title}</h3>
      </Link>
      {product.price != null ? (
        <p className="price-line">
          {product.onSale && product.compareAtPrice != null ? <s>{formatUsd(product.compareAtPrice)}</s> : null}
          <strong>{formatUsd(product.price)}</strong>
          <span>약 {formatKrw(product.price, rate)}</span>
        </p>
      ) : (
        <p>가격 미확인</p>
      )}
      <p className="small">국내 재고 미확인</p>
    </article>
  );
}
