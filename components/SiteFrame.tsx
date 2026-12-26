import Link from "next/link";
import AnimatedBrand from "./AnimatedBrand";
import SiteMenu from "./SiteMenu";
import { categoryLabel, featuredCategories } from "../lib/catalog";
import type { CategoryTone } from "../lib/category-tone";
import type { CatalogCategory } from "../lib/types";

export default function SiteFrame({ categories, children, tone = null, home = false }: { categories: CatalogCategory[]; children: React.ReactNode; tone?: CategoryTone | null; home?: boolean }) {
  const nav = featuredCategories(categories);
  const items = [
    { href: "/shop/", label: "SHOP" },
    ...nav.map((category) => ({ href: `/shop/${category.handle}/`, label: categoryLabel(category.handle, category.title) })),
    { href: "/partners/", label: "PARTNERS" },
  ];
  return (
    <div className={home ? "site home" : "site"} data-tone={tone || undefined}>
      <div className="utility">TOP GUN KOREA · 공식 수입총판 쇼핑몰</div>
      <header className="nav">
        <Link href="/" className="logo" aria-label="TOP GUN KOREA">
          <AnimatedBrand src={process.env.NEXT_PUBLIC_TOP_GUN_LOGO_URL} rainbow={home} />
        </Link>
        <SiteMenu items={items} />
      </header>
      <main>{children}</main>
      <footer className="footer">
        <div>
          <strong>TOP GUN KOREA</strong>
          <p>THE FLYING LEGEND</p>
        </div>
        <div>
          <p className="foot-label">SHOP</p>
          {nav.map((category) => (
            <p key={category.handle}><Link href={`/shop/${category.handle}/`}>{categoryLabel(category.handle, category.title)}</Link></p>
          ))}
        </div>
        <div>
          <p className="foot-label">운영사</p>
          <p>수입·배급 및 운영사 : (주)아세아홀딩스</p>
          <p>사업자등록번호 : 818-87-03578</p>
          <p>법인 등록주소 : 서울특별시 강동구 동남로 885, 1층(명일동, 양지빌딩)</p>
          <p>실제 운영사무실 : 서울특별시 강동구 동남로 885, 2층(명일동, 양지빌딩)</p>
          <p>대표이사 : 고윤</p>
          <p>대표전화 : <a href="tel:01053425301">010-5342-5301</a></p>
        </div>
        <div>
          <p className="foot-label">안내</p>
          <p>디자인 검토용 · 주문 및 결제 미제공</p>
        </div>
      </footer>
    </div>
  );
}
