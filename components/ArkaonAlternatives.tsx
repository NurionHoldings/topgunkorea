"use client";
import Link from "next/link";
import {useState} from "react";
import type {Alternative} from "../lib/arkaon";
import {formatUsd,formatKrw} from "../lib/format";
export default function ArkaonAlternatives({items,rate,unavailable}:{items:Alternative[];rate:number;unavailable:boolean}){
 const [open,setOpen]=useState(false);
 return <section className="arkaon-assist" aria-label="아르카온 상품 추천"><p className="eyebrow">ARKAON · SHOPPING ASSISTANT</p><h2>{unavailable?"선택 상품의 본사 판매 상태를 확인해 주세요":"비슷한 상품도 찾아보세요"}</h2><p>국내 재고는 아직 미확인입니다. 아래 상품은 디자인 유형과 컬렉션, 가격대를 기준으로 선정한 탐색 후보이며 구매 가능 재고를 보장하지 않습니다.</p><button type="button" aria-expanded={open} onClick={()=>setOpen(!open)}>{open?"추천 닫기":"아르카온 유사상품 추천"}</button>{open&&<div className="arkaon-grid">{items.length?items.map(p=><article key={p.handle}><Link href={"/products/"+p.handle+"/"}>{p.listImage&&<img src={p.listImage} alt={p.title} loading="lazy"/>}<h3>{p.title}</h3></Link><p>{p.reason}</p><p>{p.price!==null?formatUsd(p.price)+" · 약 "+formatKrw(p.price,rate):"가격 미확인"}</p><p>국내 재고 미확인</p><Link href={"/products/"+p.handle+"/"}>상품 상세 및 옵션 확인</Link></article>):<p>현재 조건에 맞는 추천 후보가 없습니다.</p>}</div>}<p className="small">주문·결제는 운영 승인 및 실제 재고 확인 후 제공됩니다.</p></section>
}
