import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = { title:"TOP GUN KOREA | THE FLYING LEGEND", description:"한국형 TOP GUN 브랜드 커머스 플랫폼 사전 공개 템플릿" };
export default function RootLayout({children}:{children:React.ReactNode}){return <html lang="ko"><body>{children}</body></html>}
