import Link from "next/link";
import AnimatedBrand from "./AnimatedBrand";
import { featuredCategories } from "../lib/catalog";
import type { CatalogCategory } from "../lib/types";

const labels: Record<string, string> = {
  mens: "남성",
  "new-arrivals": "신상품",
  men: "남성",
  womens: "여성",
  women: "여성",
  kids: "아동",
  accessories: "액세서리",
  heritage: "헤리티지",
  outlet: "아울렛",
};

export default function SiteFrame({ categories, children }: { categories: CatalogCategory[]; children: React.ReactNode }) {
  const nav = featuredCategories(categories);
  return (
    <>
      <div className="top">TOP GUN KOREA · 공식 수입총판 쇼핑몰 준비 중</div>
      <header className="nav">
        <Link href="/" className="logo" aria-label="TOP GUN KOREA">
          <AnimatedBrand src={process.env.NEXT_PUBLIC_TOP_GUN_LOGO_URL} />
        </Link>
        <nav className="links">
          <Link href="/shop/">SHOP</Link>
          {nav.map((category) => (
            <Link key={category.handle} href={`/shop/${category.handle}/`}>
              {labels[category.handle] || category.title}
            </Link>
          ))}
          <Link href="/partners/">PARTNERS</Link>
        </nav>
      </header>
      <main>{children}</main>
      <footer className="footer">
        <strong>TOP GUN KOREA</strong>
        <p>수입·배급 및 운영사 : (주)아세아홀딩스</p>
        <p>주소 : 서울 강동구 동남로 885, 2층</p>
        <p>대표이사 : 고 윤</p>
        <p>대표전화 : <a href="tel:01053425301">010-5342-5301</a></p>
        <p>디자인 검토용 · 주문 및 결제 미제공</p>
        <Link href="/admin/">운영 구조 미리보기</Link>
      </footer>
    </>
  );
}
