import type { CatalogProduct } from "./types";
import {toCard} from "./catalog";
const norm=(s:string|null)=>s?.trim().toLowerCase()||"";
export function alternatives(source:CatalogProduct,products:CatalogProduct[]){
 const categories=new Set(source.categories.map(c=>c.handle).filter(c=>!["all","new-arrivals","outlet","best-sellers"].includes(c)));
 return products.filter(p=>p.handle!==source.handle&&p.imageStatus==="ready"&&p.price!==null&&p.usAvailability!=="sold_out").map(p=>{
 const type=!!norm(source.productType)&&norm(source.productType)===norm(p.productType);
 const overlap=p.categories.filter(c=>categories.has(c.handle)).length;
 const gap=source.price&&p.price!==null?Math.abs(p.price-source.price)/source.price:1;
 return {p,type,overlap,score:(type?60:0)+Math.min(overlap,4)*10+Math.max(0,20-gap*20)};
 }).filter(x=>x.type||x.overlap>0).sort((a,b)=>b.score-a.score||a.p.handle.localeCompare(b.p.handle)).slice(0,4).map(x=>({...toCard(x.p),reason:x.type?"동일 상품 유형":"공통 컬렉션",domesticStock:"미확인" as const}));
}
export type Alternative=ReturnType<typeof alternatives>[number];
