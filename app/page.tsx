import Link from "next/link";
import SiteFrame from "../components/SiteFrame";
import ProductCard from "../components/ProductCard";
import { getCatalog, toCard, featuredCategories } from "../lib/catalog";

export default function Home() {
  const catalog = getCatalog();
  const hero = catalog.banners.find((banner) => banner.role === "home-banner") || catalog.banners[0];
  const featured = catalog.products.filter((product) => product.imageStatus === "ready").slice(0, 8).map(toCard);
  return (
    <SiteFrame categories={catalog.categories}>
      <section className="hero photo-hero">
        {hero ? <img className="hero-photo" src={hero.src} alt={hero.alt || "TOP GUN"} /> : null}
        <div>
          <p className="eyebrow">THE FLYING LEGEND</p>
          <h1>TOP GUN<br /><em>KOREA.</em></h1>
          <p>하늘에서 시작된 전설, 대한민국에서 만나다.</p>
          <Link className="btn" href="/shop/">EXPLORE COLLECTION ↗</Link>
        </div>
      </section>
      <section className="content">
        <p className="eyebrow">DISCOVER THE COLLECTION</p>
        <h2 className="sectionTitle">SHOP THE COLLECTION.</h2>
        <div className="shop-grid categories">
          {featuredCategories(catalog.categories).map((category) => (
            <article className="product" key={category.handle}>
              <Link href={`/shop/${category.handle}/`}>
                {category.banner ? <img src={category.banner} alt={category.title} /> : <div className="art"><span>{category.title}</span></div>}
                <h3>{category.title}</h3>
              </Link>
              <p>{category.productCount}개 상품</p>
            </article>
          ))}
        </div>
      </section>
      <section className="content" id="official-catalog">
        <p className="eyebrow">JUST ARRIVED</p>
        <h2 className="sectionTitle">THE COLLECTION.</h2>
        <p className="small">상품 {catalog.productCount}개 · 가격 확인 {catalog.generatedAt} · 환율 기준 {catalog.rate.asOf}, USD 1 = KRW {catalog.rate.usdKrw.toLocaleString("ko-KR")} ({catalog.rate.source}). 실시간 환율 및 국내 결제금액이 아닙니다.</p>
        <div className="shop-grid">
          {featured.map((product) => <ProductCard key={product.handle} product={product} rate={catalog.rate.usdKrw} />)}
        </div>
        <p><Link className="btn" href="/shop/">ALL PRODUCTS ↗</Link></p>
      </section>
      <section id="heritage" className="heritage">
        <h2>MORE THAN<br />A LEGEND.</h2>
        <div>
          <p className="eyebrow">THE HERITAGE</p>
          <p>항공 패션의 헤리티지와 한국의 라이프스타일.</p>
          <Link className="btn" href="/partners/">PARTNERSHIP GUIDE ↗</Link>
        </div>
      </section>
      <section className="cta">
        <p className="eyebrow">KOREA BUSINESS NETWORK</p>
        <h2>GROW WITH THE LEGEND.</h2>
        <p>전국 유통조직 · 공식 대리점 · 입점업체 · 기업 특판</p>
        <Link className="btn" href="/partners/">PARTNER NETWORK ↗</Link>
      </section>
    </SiteFrame>
  );
}
