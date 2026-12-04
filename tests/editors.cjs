const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const names = ['binturong','tandikan','pawikan'];

(async()=>{
  const cloud = process.env.STUDIO_CLOUD_BROWSER === '1';
  const browser = await chromium.launch({executablePath:process.env.STUDIO_CHROMIUM,
    args:cloud ? ['--no-sandbox','--disable-http2','--enable-unsafe-swiftshader','--use-angle=swiftshader'] : []});
  const context = await browser.newContext({viewport:{width:1280,height:720},ignoreHTTPSErrors:cloud});
  for (const name of names) {
    const page = await context.newPage();
    const response = await page.goto('https://studio.palawancollective.com/editors/'+name+'/',{waitUntil:'domcontentloaded',timeout:30000});
    assert.equal(response.status(),200);
    await page.waitForFunction(()=>window.wasmBindings && document.querySelector('canvas')?.width>=1000 &&
      !document.body.innerText.includes('Loading'),null,{timeout:80000});
    await page.waitForTimeout(600);
    const before = await page.screenshot();
    if (name==='binturong') await page.mouse.click(100,110);
    else if (name==='tandikan') await page.mouse.click(155,350);
    else await page.mouse.click(627,542);
    await page.waitForTimeout(850);
    const after = await page.screenshot();
    assert.ok(!before.equals(after),name+' editor did not respond to its primary action');
    console.log(name+' initialized and responded to its primary editor action');
    await page.close();
  }
  await browser.close();
})().catch(error=>{console.error(error);process.exit(1);});
