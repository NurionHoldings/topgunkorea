import { chromium } from 'playwright';
import { mkdir, writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
const root='https://topgunstore.com';
const dir='public/catalog/usa';
await mkdir(dir,{recursive:true});
const browser=await chromium.launch({headless:true});
const page=await browser.newPage({viewport:{width:1440,height:1000},deviceScaleFactor:2});
const manifest=[];
try {
 await page.goto(root+'/collections/all',{waitUntil:'domcontentloaded'});
 const links=new Set();
 for(let n=1;n<=30;n++){
 await page.goto(root+'/collections/all?page='+n,{waitUntil:'domcontentloaded'});
 const found=await page.locator('a[href*="/products/"]').evaluateAll(es=>es.map(e=>new URL(e.href).pathname.split('/products/').pop()).filter(Boolean));
 let added=0;for(const h of found){if(!links.has(h)){links.add(h);added++}}
 if(!added)break;
 }
 for(const handle of links){
 const url=root+'/products/'+encodeURIComponent(handle);
 try{
 await page.goto(url,{waitUntil:'domcontentloaded'});
 const response=await page.request.get(url+'.js');
 const product=response.ok()?await response.json():null;
 const candidates=product?.images||[];
 const images=[];
 for(const [i,raw] of candidates.entries()){
 const source=new URL(raw,root).href;
 let bytes,ext,method;
 try{
 const r=await page.request.get(source,{timeout:20000});
 const mime=r.headers()['content-type']||'';
 if(!r.ok()||!/^image\/(jpeg|png|webp)/i.test(mime))throw Error('invalid image response');
 bytes=await r.body();if(bytes.length<1024)throw Error('image too small');
 ext=mime.includes('jpeg')?'jpg':mime.includes('webp')?'webp':'png';method='original';
 }catch{
 const filename=new URL(source).pathname.split('/').pop();
 const imgs=page.locator('img');
 for(let j=0;j<await imgs.count();j++){
 const el=imgs.nth(j);
 const match=await el.evaluate((e,f)=>[e.currentSrc,e.src,e.getAttribute('srcset'),e.getAttribute('data-src')].some(s=>s&&s.includes(f)),filename);
 if(!match)continue;
 try{await el.scrollIntoViewIfNeeded();await el.evaluate(e=>e.decode());if(!await el.isVisible())continue;bytes=await el.screenshot({timeout:10000});ext='png';method='capture';break}catch{}
 }
 }
 if(!bytes){images.push({source,status:'unavailable'});continue}
 const hash=createHash('sha256').update(bytes).digest('hex');
 const file=hash+'.'+ext;await writeFile(dir+'/'+file,bytes);
 images.push({source,path:'/catalog/usa/'+file,method,sha256:hash});
 }
 manifest.push({handle,url,title:product?.title??null,images,checkedAt:new Date().toISOString(),status:product?'checked':'metadata-unavailable'});
 }catch(e){manifest.push({handle,url,status:'failed',error:String(e)})}
 }
}finally{await browser.close();await writeFile(dir+'/manifest.json',JSON.stringify(manifest,null,2))}
