import type { Metadata } from "next";
import Script from "next/script";
import "./globals.css";
export const metadata: Metadata = { title:"TOP GUN KOREA | THE FLYING LEGEND", description:"TOP GUN KOREA · 수입·배급 및 운영사 (주)아세아홀딩스 · 사전 공개 템플릿" };
const entryFlag = `try{var p=location.pathname;if((p==="/"||p==="/index.html")&&!sessionStorage.getItem("tg-home-entry")&&!matchMedia("(prefers-reduced-motion: reduce)").matches){document.documentElement.classList.add("tg-entry");setTimeout(function(){if(!document.querySelector(".entry-gate"))document.documentElement.classList.remove("tg-entry")},4000)}}catch(e){}`;
export default function RootLayout({children}:{children:React.ReactNode}){return <html lang="ko"><body><Script id="tg-entry-flag" strategy="beforeInteractive">{entryFlag}</Script>{children}</body></html>}
