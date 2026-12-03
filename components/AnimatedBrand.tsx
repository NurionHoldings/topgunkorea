"use client";
import {useState} from "react";
export default function AnimatedBrand({src}:{src?:string}){
 const [failed,setFailed]=useState(false);
 return <span className="tg-motion">{src&&!failed?<img src={src} alt="TOP GUN" onError={()=>setFailed(true)}/>:<span>TOP GUN</span>}<span className="tg-sheen" aria-hidden="true"/><span className="tg-country">KOREA</span><span className="tg-lights" aria-hidden="true"><i/><i/><i/></span></span>;
}
