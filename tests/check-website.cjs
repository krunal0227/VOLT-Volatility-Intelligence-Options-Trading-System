const {chromium}=require("playwright");
const {pathToFileURL}=require("node:url");
const assert=require("node:assert/strict");
const url=process.argv[2]==="--public"?"http://127.0.0.1:8797/":process.argv[2]||pathToFileURL(process.cwd()+"/results/09_reports/dashboard.html").href;
(async()=>{
 const browser=await chromium.launch({headless:true,args:["--disable-background-networking","--disable-sync","--no-first-run"]});
 const errors=[];
 try{
  for(const [width,height] of [[1440,960],[390,844],[1024,800]]){
   const page=await browser.newPage({viewport:{width,height}});
   page.setDefaultTimeout(9000);
   page.on("pageerror",e=>errors.push(e.message));
   if(process.argv[2]==="--public"){
     await page.route("**/*",async route=>{
       const name=new URL(route.request().url()).pathname.slice(1)||"index.html";
       const type={"index.html":"text/html","loader.js":"application/javascript","app.js":"application/javascript","reports.js":"application/javascript","research.bin":"application/octet-stream","style.css":"text/css"}[name];
       if(!type)return route.abort();
       await route.fulfill({path:process.cwd()+"/scripts/publish/public/"+name,contentType:type});
     });
   }
   await page.goto(url);
   await page.waitForSelector("#wave");
   await page.locator("#wave").press("ArrowRight");
   assert.match(await page.locator("#surfaceReadout").innerText(),/strike/);
   await page.locator("#walk").click();
   assert.equal(await page.locator("[data-step]").count(),13);
   await page.locator("[data-step='3']").click();
   await page.locator("#settle").fill("4200");
   assert.match(await page.locator("#payoffValue").innerText(),/10,000/);
   await page.locator("#advance").click();
   assert.match(await page.locator("#lesson").innerText(),/Step 5 of 13/i);
   await page.locator("[data-step='9']").click();
   await page.locator("#lesson [data-trade]").click();
   await page.locator("dialog .close").click();
   await page.locator(".hero [data-page=overview]").click();
   await page.waitForSelector("#equity");
   await page.locator('#range button[data-value="2022"]').click();
   await page.locator('#equity').hover();
   assert(await page.locator(".tip").isVisible());
   await page.locator("#symbol").selectOption("SPY");
   await page.locator("[data-trade]").first().click();
   await page.locator("dialog .close").click();
   await page.locator('[data-page="trades"]').last().click();
   await page.locator("#sideFilter").selectOption("1");
   await page.locator("#sort").selectOption("best");
   await page.locator("#query").fill("2024");
   await page.locator("#query").fill("");
   await page.locator("#symbol").selectOption("QQQ");
   for(const name of ["monitor","pricing","performance","volatility","risk","experiments","files","methods","overview"]){
     await page.goto(url+"#"+name);
     await page.locator('nav button[data-page="'+name+'"][aria-current]').waitFor({state:"attached"});
     if(name==="volatility"){
       await page.locator("#sampleDay").selectOption({index:0});
       await page.locator("#expiry").selectOption({index:1});
     }
     if(name==="risk")await page.locator("#riskDate").selectOption({index:1});
     if(name==="monitor")await page.locator("#marketDay").selectOption({index:2});
     if(name==="pricing"){
       await page.locator("#pricingModel").selectOption("future");
       await page.locator("#volatilityInput").fill("25");
       assert((await page.locator("#valuation").innerText()).includes("$"));
     }
     if(name==="experiments")assert(await page.locator("#orders tbody tr").count()>0);
     if(name==="files"){
       await page.locator("#query").fill("trades");
       await page.locator("#category").selectOption("05");
       assert(await page.locator(".files tbody tr").count()>0);
       await page.locator("[data-preview]").first().click();
       await page.locator("dialog table").waitFor();
       await page.locator("dialog .close").click();
       const download=page.waitForEvent("download");
       await page.locator(".file-action a").first().click();
       assert((await download).suggestedFilename().endsWith(".csv"));
     }
     const w=await page.evaluate(()=>document.documentElement.scrollWidth);
     if(w>width)errors.push(name+" horizontal overflow "+w+" / "+width);
   }
   await page.close();
   console.log("Checked",width);
  }
  console.log(errors);
  assert.deepEqual(errors,[]);
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
