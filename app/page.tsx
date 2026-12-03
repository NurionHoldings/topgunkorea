import Link from "next/link";
import "./flight-home.css";
import SiteFrame from "../components/SiteFrame";
import ProductCard from "../components/ProductCard";
import { categoryLabel, featuredCategories, getCatalog, toCard } from "../lib/catalog";

export default function Home() {
  const catalog = getCatalog();
  const hero = catalog.banners.find((banner) => banner.role === "home-banner") || catalog.banners[0];
  const departments = featuredCategories(catalog.categories);
  const ready = catalog.products.filter((product) => product.imageStatus === "ready").map(toCard);
  const arrived = ready.filter((product) => product.categories.includes("new-arrivals")).slice(0, 4);
  const featured = arrived.length ? arrived : ready.slice(0, 4);
  const lead = featured[0];
  const side = featured.slice(1, 3);
  const rest = ready.filter((product) => !featured.some((item) => item.handle === product.handle)).slice(0, 4);
  const tiles = ["men", "women", "kids", "accessories"]
    .map((handle) => departments.find((category) => category.handle === handle) || catalog.categories.find((category) => category.handle === handle))
    .filter((category): category is NonNullable<typeof category> => Boolean(category));

  return (
    <SiteFrame categories={catalog.categories}>
      <div className="flight-home">
      <section className="stage">
        {hero ? <img className="hero-photo" src={hero.src} alt={hero.alt || "TOP GUN"} /> : null}
        <div className="stage-copy">
          <p className="eyebrow">THE FLYING LEGEND</p>
          <h1>TOP GUN</h1>
          <p className="flight-sub">Beyond the Sky.</p>
          <p className="flight-ko">하늘을 향한 열망, 시대를 초월하는 품격.</p>
          <Link className="pill" href="/shop/">DISCOVER MORE</Link>
        </div>
      </section>

      <nav className="dept" aria-label="카테고리">
        {departments.map((category) => (
          <Link key={category.handle} href={`/shop/${category.handle}/`}>
            <span>{categoryLabel(category.handle, category.title)}</span>
            <small>{category.productCount}</small>
          </Link>
        ))}
      </nav>

      <div className="flight-heading">
        <p className="eyebrow">THE COLLECTIONS</p>
        <h2>Explore the world of flight.</h2>
        <p>탑건의 컬렉션을 만나보세요.</p>
      </div>
      <section className="mosaic">
        {tiles.map((category, index) => (
          <Link className={index === 0 ? "tile tall" : "tile"} key={category.handle} href={`/shop/${category.handle}/`}>
            {category.banner ? <img src={category.banner} alt="" /> : <span className="tile-fallback" />}
            <span>
              <small>{category.productCount}개 상품</small>
              {categoryLabel(category.handle, category.title)}
            </span>
          </Link>
        ))}
      </section>

      <section className="edit">
        <div className="edit-head">
          <p className="eyebrow">JUST ARRIVED</p>
          <h2>Just arrived</h2>
        </div>
        <div className="feature-row">
          <div>{lead ? <ProductCard product={lead} rate={catalog.rate.usdKrw} /> : null}</div>
          <div className="feature-side">
            {side.map((product) => <ProductCard key={product.handle} product={product} rate={catalog.rate.usdKrw} />)}
          </div>
        </div>
        <div className="shop-grid quiet-grid">
          {rest.map((product) => <ProductCard key={product.handle} product={product} rate={catalog.rate.usdKrw} />)}
        </div>
        <p className="center-link"><Link className="text-link" href="/shop/">전체 상품 보기</Link></p>
        <p className="small rate-note">상품 {catalog.productCount}개 · 가격 확인 {catalog.generatedAt} · 환율 기준 {catalog.rate.asOf}, USD 1 = KRW {catalog.rate.usdKrw.toLocaleString("ko-KR")}. 출처 {catalog.rate.source}{catalog.rate.publisher ? ` (${catalog.rate.publisher})` : ""}. IMF 대표환율은 적용하지 않았습니다. 실시간 환율 및 국내 결제금액이 아닙니다.</p>
      </section>

      <section className="band">
        <p className="eyebrow">KOREA</p>
        <h2>하늘에서 시작된 전설,<br />대한민국에서 만나다.</h2>
        <Link className="text-link light" href="/partners/">유통 조직 안내</Link>
      </section>
    </div>
    </SiteFrame>
  );
}
