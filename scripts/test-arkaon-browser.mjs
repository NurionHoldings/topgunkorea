import {chromium} from "playwright";
import {spawn} from "node:child_process";
import {mkdir} from "node:fs/promises";
import assert from "node:assert/strict";
await mkdir("browser-evidence",{recursive:true});
const server=spawn("python3",["-m","http.server","4173","--directory","out"],{stdio:"ignore"});
let browser;
try{
 for(let i=0;i<50;i++){try{if((await fetch("http://127.0.0.1:4173/")).ok)break}catch{}await new Promise(r=>setTimeout(r,200))}
 browser=await chromium.launch();
 for(const width of [320,360,390,430]){
 const page=await browser.newPage({viewport:{width,height:844}});
 await page.goto("http://127.0.0.1:4173/");
 const footer=page.locator("footer");
 await footer.scrollIntoViewIfNeeded();
 assert.match(await footer.innerText(),/법인 등록주소.*1층/);
 assert.match(await footer.innerText(),/실제 운영사무실.*2층/);
 assert.ok(await footer.evaluate(e=>[...e.querySelectorAll("p")].every(p=>p.scrollWidth<=p.clientWidth+1&&p.getBoundingClientRect().right<=innerWidth+1)));
 await footer.screenshot({path:"browser-evidence/footer-"+width+".png"});
 await page.close();
 }
 const page=await browser.newPage({viewport:{width:390,height:844}});
 await page.goto("http://127.0.0.1:4173/");
 await page.locator('a[href^="/products/"]').first().click();
 await page.getByRole("button",{name:"아르카온 유사상품 추천"}).click();
 const panel=page.locator(".arkaon-assist");
 assert.match(await panel.innerText(),/국내 재고 미확인/);
 assert.equal(await panel.getByRole("button",{name:/결제|주문/}).count(),0);
 assert.ok(await panel.locator('a[href^="/products/"]').count()>0);
 await panel.screenshot({path:"browser-evidence/recommendations.png"});
}finally{await browser?.close();server.kill()}
