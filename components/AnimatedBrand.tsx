"use client";
import {useState} from "react";
export default function AnimatedBrand({src}:{src?:string}){
 const [failed,setFailed]=useState(false);
 const url=src||"/brand/topgun-logo.png";
 return <span className="tg-motion">{!failed?<span className="tg-art"><img src={url} alt="TOP GUN" onError={()=>setFailed(true)}/><span className="tg-metal" aria-hidden="true"/><span className="tg-wing tg-left" aria-hidden="true"/><span className="tg-wing tg-right" aria-hidden="true"/><span className="tg-star" aria-hidden="true"/><span className="tg-bars" aria-hidden="true"/></span>:<span>TOP GUN</span>}<span className="tg-country">KOREA</span></span>;
}
