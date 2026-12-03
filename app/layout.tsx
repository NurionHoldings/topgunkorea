import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = { title:"TOP GUN KOREA | THE FLYING LEGEND", description:"TOP GUN KOREA · 수입·배급 및 운영사 (주)아세아홀딩스 · 사전 공개 템플릿" };
export default function RootLayout({children}:{children:React.ReactNode}){return <html lang="ko"><body>{children}</body></html>}
