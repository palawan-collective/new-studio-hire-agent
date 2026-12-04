const assert = require('node:assert/strict');
const {randomUUID} = require('node:crypto');
const {chromium} = require('playwright');

const url = process.env.STUDIO_TEST_URL || 'http://127.0.0.1:3000';
const widths = [1920,1440,1024,768,430,390,360];

async function navigation(page, label) {
  const button = page.locator('#nav [data-nav]').filter({hasText:label}).first();
  const menu = page.getByRole('button',{name:'Toggle navigation'});
  if (await menu.isVisible() && await menu.getAttribute('aria-expanded')!=='true') await menu.click();
  await button.click();
}

(async () => {
  const browser = await chromium.launch({executablePath:process.env.STUDIO_CHROMIUM,
    args:process.env.STUDIO_CHROMIUM ? ['--no-sandbox'] : []});
  const context = await browser.newContext();
  const page = await context.newPage();
  const errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  page.on('console',message=>{if(message.type()==='error') errors.push(message.text());});
  await page.goto(url,{waitUntil:'domcontentloaded'});
  await page.locator('.hero h1').waitFor();
  assert.equal(await page.locator('[data-nav=Admin]').count(),0);
  for (const width of widths) {
    await page.setViewportSize({width,height:900});
    await page.locator('img').evaluateAll(elements=>Promise.all(elements.map(img=>img.decode())));
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'Horizontal overflow at '+width);
    const minimum = await page.locator('[data-nav=Home]').evaluate(element=>element.getBoundingClientRect().height);
    assert.ok(minimum>=44,'Navigation target is too short');
    console.log('Viewport '+width+' px: no overflow, all images decoded');
  }
  await page.getByRole('button',{name:'Toggle theme'}).click();
  await page.locator('body.light').waitFor();
  await page.getByRole('button',{name:'Toggle theme'}).click();
  assert.equal(await page.locator('body.light').count(),0);
  for(const [section,heading] of [
    ['Tools','Tool catalogue'],['Projects','Projects'],['Agents','Agents'],['Automations','Automations'],
    ['Integrations','Integrations'],['AI & Models','AI & Models'],['Storage','Storage'],
    ['Team','Team'],['Help','Studio Guide'],['Settings','Settings'],['Checkout','Checkout'],['Orders','Orders'],
  ]) {
    await navigation(page,section);
    await page.getByRole('heading',{name:heading,exact:true}).waitFor();
  }
  await page.setViewportSize({width:1440,height:1050});
  await navigation(page,'Help');
  await page.getByRole('button',{name:'How do I edit a photo?'}).click();
  await page.getByRole('dialog').getByText(/Open Bangka Studio and choose Binturong/).waitFor();
  await page.keyboard.press('Escape');
  await navigation(page,'Checkout');
  await page.getByRole('button',{name:'Get access',exact:true}).click();
  await page.getByRole('button',{name:'Activate free access'}).click();
  await page.getByRole('button',{name:'Create an account',exact:true}).click();
  const email='browser-'+randomUUID().slice(0,10)+'@example.invalid';
  await page.getByLabel('Email',{exact:true}).fill(email);
  await page.getByLabel('Password',{exact:true}).fill('Acceptance-browser-'+randomUUID());
  await page.locator('#authForm button[type=submit]').click();
  await page.getByRole('button',{name:'Activate free access'}).click({timeout:30000});
  await page.getByRole('heading',{name:'Free access activated'}).waitFor({timeout:30000});
  assert.equal(await page.locator('[data-nav=Admin]').count(),0);
  await page.getByRole('dialog').getByRole('button',{name:'Browse tools'}).click();
  await page.getByRole('heading',{name:'Tool catalogue'}).waitFor();
  await page.getByRole('button',{name:'Open Bangka Studio details'}).click();
  for (const name of ['Binturong','Tandikan','Pawikan']) {
    const launch = page.getByRole('dialog').getByRole('link',{name:new RegExp(name)});
    assert.equal(await launch.getAttribute('href'),'https://studio.palawancollective.com/editors/'+name.toLowerCase()+'/');
  }
  await page.getByRole('dialog').getByRole('button',{name:'Close'}).click();
  await navigation(page,'Projects');
  await page.getByRole('button',{name:'Add record'}).click();
  await page.getByLabel('Name',{exact:true}).fill('Browser acceptance project');
  await page.getByLabel('Folder',{exact:true}).fill('Launch');
  await page.getByRole('button',{name:'Save record'}).click();
  await page.getByText('Browser acceptance project',{exact:true}).waitFor({timeout:30000});
  await page.getByRole('button',{name:'Edit',exact:true}).click();
  await page.getByLabel('Name',{exact:true}).fill('Renamed acceptance project');
  await page.getByRole('button',{name:'Save record'}).click();
  await page.getByText('Renamed acceptance project',{exact:true}).waitFor({timeout:30000});
  await page.getByRole('button',{name:'Delete',exact:true}).click();
  await page.getByRole('button',{name:'Confirm',exact:true}).click();
  await page.getByText('Nothing here yet.').waitFor({timeout:30000});
  assert.deepEqual(errors,[]);
  console.log('Sidebar pages, theme, Studio Guide, customer sign-up, free checkout and project CRUD passed');

  if (process.env.STUDIO_TEST_ADMIN_EMAIL && process.env.STUDIO_TEST_ADMIN_PASSWORD) {
    const admin = await browser.newPage({viewport:{width:1440,height:1000}});
    await admin.goto(url);
    await admin.getByRole('button',{name:'Sign in',exact:true}).click({timeout:30000});
    await admin.getByLabel('Email',{exact:true}).fill(process.env.STUDIO_TEST_ADMIN_EMAIL);
    await admin.getByLabel('Password',{exact:true}).fill(process.env.STUDIO_TEST_ADMIN_PASSWORD);
    await admin.locator('#authForm button[type=submit]').click();
    await navigation(admin,'Admin');
    await admin.getByRole('heading',{name:'Application registry'}).waitFor({timeout:30000});
    const draftName = 'Browser catalogue check '+randomUUID().slice(0,8);
    const editedName = 'Edited '+draftName;
    await admin.getByRole('button',{name:'Add application'}).click();
    await admin.getByLabel('Name',{exact:true}).fill(draftName);
    await admin.getByRole('button',{name:'Preview',exact:true}).click();
    await admin.getByRole('dialog').getByRole('heading',{name:draftName}).waitFor();
    await admin.getByRole('dialog').getByRole('button',{name:'Close'}).click();
    await admin.getByRole('button',{name:'Save application'}).click();
    const row=admin.locator('.item').filter({hasText:draftName}).first();
    await row.waitFor({timeout:30000});
    await row.getByRole('button',{name:'Edit',exact:true}).click();
    await admin.getByLabel('Name',{exact:true}).fill(editedName);
    await admin.getByRole('button',{name:'Save application'}).click();
    const edited=admin.locator('.item').filter({hasText:editedName}).first();
    await edited.getByRole('button',{name:'Move '+editedName+' up'}).click({timeout:30000});
    await admin.getByText(editedName,{exact:true}).waitFor({timeout:30000});
    await edited.getByRole('button',{name:'Delete',exact:true}).click();
    await admin.getByRole('button',{name:'Confirm',exact:true}).click();
    await edited.waitFor({state:'detached',timeout:30000});
    for(const tab of ['Website','Checkout','Media','Guide','Skills','Agents','Integrations','Models','Users','Orders','Audit']){
      await admin.locator('.actions.panel').getByRole('button',{name:tab,exact:true}).click();
      await admin.locator('#adminContent h2').first().waitFor({timeout:30000});
    }
    await admin.locator('.actions.panel').getByRole('button',{name:'Media',exact:true}).click();
    await admin.getByLabel('Upload images or videos').setInputFiles(['assets/logo.webp','tests/sample.mp4']);
    for (const file of ['logo.webp','sample.mp4']) {
      const row=admin.locator('.item').filter({has:admin.getByText(file,{exact:true})});
      await row.getByRole('button',{name:'Preview',exact:true}).click({timeout:30000});
      await admin.getByRole('dialog').getByRole('heading',{name:file}).waitFor();
      await admin.getByRole('dialog').getByRole('button',{name:'Close'}).click();
      await row.getByRole('button',{name:'Delete',exact:true}).click();
      await admin.getByRole('button',{name:'Confirm',exact:true}).click();
      await row.waitFor({state:'detached',timeout:30000});
    }
    console.log('Admin sign-in, application preview, create, edit, reorder, delete, multi-upload and all admin tabs passed');
  }
  await browser.close();
})().catch(error=>{console.error(error);process.exit(1);});
