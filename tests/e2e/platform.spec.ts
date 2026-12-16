import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { Buffer } from 'node:buffer';
import {mkdirSync} from 'node:fs';
const screenshotDirectory='docs/screenshots/completion';
mkdirSync(screenshotDirectory,{recursive:true});

function archive(files:Record<string,string>){
 let offset=0;const entries:Buffer[]=[],central:Buffer[]=[];
 for(const [name,text] of Object.entries(files)){
  const filename=Buffer.from(name),data=Buffer.from(text);let crc=0xffffffff;
  for(const byte of data){crc^=byte;for(let i=0;i<8;i++)crc=(crc>>>1)^((crc&1)?0xedb88320:0);}
  crc=(crc^0xffffffff)>>>0;
  const local=Buffer.alloc(30);local.writeUInt32LE(0x04034b50);local.writeUInt16LE(20,4);local.writeUInt32LE(crc,14);local.writeUInt32LE(data.length,18);local.writeUInt32LE(data.length,22);local.writeUInt16LE(filename.length,26);
  const c=Buffer.alloc(46);c.writeUInt32LE(0x02014b50);c.writeUInt16LE(20,4);c.writeUInt16LE(20,6);c.writeUInt32LE(crc,16);c.writeUInt32LE(data.length,20);c.writeUInt32LE(data.length,24);c.writeUInt16LE(filename.length,28);c.writeUInt32LE(offset,42);
  entries.push(local,filename,data);central.push(c,filename);offset+=30+filename.length+data.length;
 }
 const directory=Buffer.concat(central),end=Buffer.alloc(22);end.writeUInt32LE(0x06054b50);end.writeUInt16LE(Object.keys(files).length,8);end.writeUInt16LE(Object.keys(files).length,10);end.writeUInt32LE(directory.length,12);end.writeUInt32LE(offset,16);
 return Buffer.concat([...entries,directory,end]);
}

test('marketing navigation, responsive layouts, themes and accessibility',async({page},testInfo)=>{
 const errors:string[]=[];page.on('pageerror',error=>errors.push(error.message));
 await page.goto('/');await expect(page.getByRole('heading',{name:/Know what changes before you ship/})).toBeVisible();
 expect((await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21aa']).analyze()).violations).toEqual([]);
 await page.screenshot({path:testInfo.outputPath('home-desktop.png'),fullPage:true,animations:'disabled'});
 await page.getByRole('button',{name:'Choose appearance'}).click();await page.getByRole('menuitem',{name:/Dark/}).click();
 await expect(page.locator('html')).toHaveAttribute('data-theme','dark');
 expect((await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa']).analyze()).violations).toEqual([]);
 await page.screenshot({path:testInfo.outputPath('home-dark.png'),fullPage:true,animations:'disabled'});
 await page.getByRole('button',{name:'Choose appearance'}).click();await page.getByRole('menuitem',{name:/Light/}).click();
 await page.getByRole('navigation',{name:'Main navigation'}).getByRole('link',{name:'Features'}).click();
 await expect(page.getByRole('heading',{name:/Understand the change/})).toBeVisible();
 await page.getByRole('navigation',{name:'Main navigation'}).getByRole('link',{name:'Home',exact:true}).click();
 await page.goto('/');await expect(page.getByRole('heading',{name:/Know what changes before you ship/})).toBeVisible();
 const lightBackground=await page.locator('body').evaluate(element=>getComputedStyle(element).backgroundColor);expect(lightBackground).toBe('rgb(255, 255, 255)');
 await page.getByRole('button',{name:'Choose appearance'}).click();await page.getByRole('menuitem',{name:/Dark/}).click();await expect(page.locator('html')).toHaveAttribute('data-theme','dark');
 const darkBackground=await page.locator('body').evaluate(element=>getComputedStyle(element).backgroundColor);expect(darkBackground).toBe('rgb(23, 23, 23)');
 await page.reload();await expect(page.locator('html')).toHaveAttribute('data-theme','dark');await page.getByRole('button',{name:'Choose appearance'}).click();await page.getByRole('menuitem',{name:/Light/}).click();
 for(const width of [1920,1440,1280,1024,768,390,360]){await page.setViewportSize({width,height:900});await expect(page.locator('.home-actions')).toBeVisible();expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();await page.screenshot({path:testInfo.outputPath(`home-${width}.png`),fullPage:true,animations:'disabled'});}
 await page.emulateMedia({reducedMotion:'reduce'});await page.reload();
 await page.locator('.home-actions').getByRole('link',{name:'Open workspace'}).click();await expect(page.getByRole('heading',{name:'Sign in to Nerva X'})).toBeVisible();
 expect(errors).toEqual([]);
});

test('demo displays actual graph and measured verification',async({page},testInfo)=>{
 await page.goto('/demo');await page.getByRole('button',{name:'Analyze example',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Change Impact Analysis'})).toBeVisible();
 await expect(page.locator('.dependency-list')).toBeVisible();
 await expect(page.getByText('Resolved call paths and source evidence',{exact:true})).toBeVisible();
 await page.screenshot({path:testInfo.outputPath('impact-2d.png'),fullPage:true,animations:'disabled'});
 await page.getByLabel('Search functions').fill('invoice');
 await page.getByRole('button',{name:/tests.test_shop.test_invoice/}).click();
 await expect(page.locator('.source-detail')).toContainText('shop.subtotal');
 await page.getByLabel('Search functions').clear();await page.getByRole('combobox',{name:/^Show/}).selectOption('tests');
 const download=page.waitForEvent('download');await page.getByRole('button',{name:/Export report/}).click();expect((await download).suggestedFilename()).toBe('codepulse-analysis.json');
 await page.getByRole('button',{name:'Run fixture verification'}).click();
 await expect(page.getByRole('heading',{name:'Measured fixture outcomes'})).toBeVisible();
 expect(await page.locator('.fail').count()).toBe(3);
 await page.screenshot({path:testInfo.outputPath('demo-results.png'),fullPage:true,animations:'disabled'});
 expect((await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa']).analyze()).violations).toEqual([]);
});

test('GA4 is consent-gated and excludes payment callbacks',async({page})=>{
 test.skip(!process.env.NEXT_PUBLIC_GA_MEASUREMENT_ID,'Requires the configured GA4 measurement ID.');
 await page.goto('/');
 await expect(page.getByRole('complementary',{name:'Analytics consent'})).toBeVisible();
 expect(await page.locator('script[src*="googletagmanager.com"]').count()).toBe(0);
 await page.getByRole('button',{name:'Reject'}).click();
 expect(await page.locator('script[src*="googletagmanager.com"]').count()).toBe(0);
 await page.getByRole('button',{name:'Change'}).click();
 await page.getByRole('button',{name:'Accept analytics'}).click();
 await expect.poll(()=>page.locator('script[src*="googletagmanager.com"]').count()).toBe(1);
 const callbackPage=await page.context().newPage();
 await callbackPage.goto('/pricing?cashfree_order_id=callback-test');
 expect(await callbackPage.locator('script[src*="googletagmanager.com"]').count()).toBe(0);
 expect(await callbackPage.getByRole('complementary',{name:'Analytics consent'}).count()).toBe(0);
 await callbackPage.close();
 await page.getByRole('button',{name:'Revoke'}).click();
 await expect(page.getByRole('complementary',{name:'Analytics consent'})).toBeVisible();
});

test('fresh public visitors can choose analytics consent without provider configuration',async({page})=>{
 await page.goto('/');
 await expect(page.getByRole('complementary',{name:'Analytics consent'})).toBeVisible();
 await expect(page.getByRole('button',{name:'Accept analytics'})).toBeVisible();
 await expect(page.getByRole('button',{name:'Reject'})).toBeVisible();
 expect(await page.locator('script[src*="googletagmanager.com"]').count()).toBe(0);
 expect(await page.locator('script[src*="clarity.ms/tag"]').count()).toBe(0);
});

test('GA4 conversions require consent, deduplicate and exclude sandbox purchases',async({page})=>{
 test.skip(!process.env.NEXT_PUBLIC_GA_MEASUREMENT_ID,'Requires the configured GA4 measurement ID.');
 await page.goto('/demo');
 await page.getByRole('button',{name:'Analyze example',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Change Impact Analysis'})).toBeVisible();
 expect(await page.evaluate(()=>window.dataLayer?.some(item=>Array.from(item as ArrayLike<unknown>)[1]==='demo_view'))).toBeFalsy();
 await page.getByRole('complementary',{name:'Analytics consent'}).getByRole('button',{name:'Accept analytics'}).click();
 await expect.poll(()=>page.locator('script[src*="googletagmanager.com"]').count()).toBe(1);
 await page.getByRole('button',{name:'Analyze example again',exact:true}).click();
 await expect.poll(()=>page.evaluate(()=>window.dataLayer?.some(item=>Array.from(item as ArrayLike<unknown>)[1]==='demo_view'))).toBeTruthy();
 const demoEvents=await page.evaluate(()=>window.dataLayer?.filter(item=>Array.from(item as ArrayLike<unknown>)[1]==='demo_view').length||0);
 expect(demoEvents).toBe(1);
 await page.goto('/pricing');
 await expect.poll(()=>page.evaluate(()=>window.dataLayer?.some(item=>Array.from(item as ArrayLike<unknown>)[1]==='pricing_view'))).toBeTruthy();
 expect(await page.evaluate(()=>window.dataLayer?.some(item=>Array.from(item as ArrayLike<unknown>)[1]==='purchase'))).toBeFalsy();
});

test('Clarity is consent-gated, masked and stops on sensitive navigation',async({page})=>{
 test.skip(!process.env.NEXT_PUBLIC_CLARITY_PROJECT_ID,'Requires the configured Clarity project ID.');
 await page.goto('/');
 await expect(page.getByRole('complementary',{name:'Analytics consent'})).toBeVisible();
 expect(await page.locator('script[src*="clarity.ms/tag"]').count()).toBe(0);
 await page.getByRole('button',{name:'Reject'}).click();
 expect(await page.locator('script[src*="clarity.ms/tag"]').count()).toBe(0);
 await page.getByRole('button',{name:'Change'}).click();
 await page.getByRole('button',{name:'Accept analytics'}).click();
 await expect.poll(()=>page.locator('script[src*="clarity.ms/tag"]').count()).toBe(1);
 expect(await page.locator('body[data-clarity-mask="True"]').count()).toBe(1);
 await page.getByRole('button',{name:'Cookie preferences'}).click();
 await expect(page.getByRole('complementary',{name:'Analytics consent'})).toBeVisible();
 await page.getByRole('button',{name:'Keep analytics'}).click();
 await page.getByRole('link',{name:'Open Workspace',exact:true}).click();
 await expect(page).toHaveURL(/\/login/);
 await expect.poll(()=>page.evaluate(()=>window.__nervaxClarityDisabled)).toBe(true);
 const contactPage=await page.context().newPage();
 await contactPage.goto('/contact');
 expect(await contactPage.locator('script[src*="clarity.ms/tag"]').count()).toBe(0);
 expect(await contactPage.getByRole('complementary',{name:'Analytics consent'}).count()).toBe(0);
 await contactPage.close();
 await page.goto('/');
 await expect(page.getByRole('button',{name:'Revoke'})).toBeVisible();
 await page.getByRole('button',{name:'Revoke'}).click();
 await expect(page.getByRole('complementary',{name:'Analytics consent'})).toBeVisible();
});

test('legacy GA4 consent does not silently authorize Clarity',async({page})=>{
 test.skip(!process.env.NEXT_PUBLIC_CLARITY_PROJECT_ID,'Requires the configured Clarity project ID.');
 await page.addInitScript(()=>{localStorage.setItem('nervax-analytics-consent','accepted');localStorage.setItem('nervax-ga-consent','accepted');localStorage.removeItem('nervax-clarity-consent');});
 await page.goto('/');
 await expect(page.getByRole('complementary',{name:'Analytics consent'})).toBeVisible();
 expect(await page.locator('script[src*="clarity.ms/tag"]').count()).toBe(0);
 await page.getByRole('button',{name:'Keep analytics'}).click();
 await expect.poll(()=>page.locator('script[src*="clarity.ms/tag"]').count()).toBe(1);
});

test('account, ZIP snapshots, comparison, source, history, candidate approval and settings',async({page},testInfo)=>{
 test.skip(!process.env.CODEPULSE_AUTH_STORAGE_STATE,'Requires a real authenticated Auth.js storage state.');
 const errors:string[]=[];page.on('pageerror',error=>errors.push(error.message));
 await page.goto('/workspace');
 await expect(page.getByRole('heading',{name:'Projects',exact:true})).toBeVisible();
 await page.getByLabel('Project name',{exact:true}).fill('Browser verification');await page.getByRole('button',{name:'Create project'}).click();
 await page.getByRole('complementary',{name:'Project sections'}).getByRole('button',{name:'Import repository',exact:true}).click();
 const files={'shop.py':'def subtotal(x,y):\n    return x+y\n\ndef checkout(x,y):\n    return subtotal(x,y)\n','tests/test_shop.py':'from shop import checkout\n\ndef test_checkout():\n    assert checkout(1,2)==3\n'};
 for(const [label,source] of [['baseline',files],['changed',{...files,'shop.py':files['shop.py'].replace('x+y','x-y')}]] as const){
  await page.getByRole('complementary',{name:'Project sections'}).getByRole('button',{name:'Import repository',exact:true}).click();await page.getByLabel('Snapshot label').fill(label);
  await page.getByLabel('Repository archive').setInputFiles({name:`${label}.zip`,mimeType:'application/zip',buffer:archive(source)});
  await page.getByRole('button',{name:'Import ZIP'}).click();await expect(page.getByRole('heading',{name:'Compare snapshots or investigate a function'})).toBeVisible();
 }
 await page.reload();
 await expect(page.getByRole('combobox',{name:'Working snapshot'})).toHaveValue('changed');
 await expect(page.getByLabel('Function to investigate')).toHaveValue('shop.checkout');
 await page.getByLabel('Compare with a previous snapshot').selectOption({label:'baseline'});await page.getByRole('button',{name:'Analyze impact'}).click();
 await expect(page.getByRole('heading',{name:'Change Impact Analysis'})).toBeVisible();
 await page.getByRole('button',{name:'Dependency list',exact:true}).click();
 await page.getByRole('button',{name:/shop.subtotal.*shop.py:1/}).click();await page.getByRole('button',{name:/Open shop.py:1/}).click();
 await expect(page.locator('.source-view')).toContainText('return x-y');await page.getByRole('button',{name:'Close source'}).click();
 await page.getByRole('button',{name:'History',exact:true}).click();await page.getByRole('button',{name:/Analysis complete/}).click();await expect(page.getByRole('heading',{name:'Change Impact Analysis'})).toBeVisible();
 await page.getByRole('button',{name:'AI Code Assistant',exact:true}).click();await page.getByLabel('Function to investigate').selectOption('shop.subtotal');await page.getByLabel('Question',{exact:true}).fill('subtotal');await page.getByRole('button',{name:'Investigate source'}).click();await expect(page.getByRole('heading',{name:'Investigation trace'})).toBeVisible();
 await page.getByRole('button',{name:'Regression Lab',exact:true}).click();await expect(page.getByText('Imported test execution is disabled.',{exact:false})).toBeVisible();
 await page.getByRole('button',{name:'Fix Studio',exact:true}).click();await page.getByRole('combobox',{name:/^Source file/}).selectOption('shop.py');
 await page.getByLabel('Proposed correction').fill(files['shop.py']);await page.getByLabel('Root-cause hypothesis and supporting evidence').fill('shop.py:2 subtracts rather than adds. Candidate is unverified.');
 await page.getByRole('button',{name:'Ask local model'}).click();await expect(page.getByRole('alert').filter({hasText:/AI provider unavailable/})).toBeVisible();
 await page.getByRole('button',{name:'Prepare patch'}).click();await expect(page.getByRole('heading',{name:'Candidate · proposed'})).toBeVisible();
 await page.getByRole('button',{name:'Approve candidate'}).click();await expect(page.getByRole('heading',{name:'Candidate · approved'})).toBeVisible();
 await page.getByRole('button',{name:'Request verification'}).click();await expect(page.getByRole('alert').filter({hasText:/Imported execution is disabled/})).toBeVisible();
 const patchDownload=page.waitForEvent('download');await page.getByRole('button',{name:'Download patch'}).click();expect((await patchDownload).suggestedFilename()).toBe('codepulse-candidate.patch');
 await page.getByRole('button',{name:'Reject',exact:true}).click();await expect(page.getByRole('heading',{name:'Candidate · rejected'})).toBeVisible();
 await page.screenshot({path:testInfo.outputPath('fix-studio.png'),fullPage:true,animations:'disabled'});
 for(const width of [1920,1440,1280,1024,768,390,360]){await page.setViewportSize({width,height:1000});for(const section of ['Overview','Import repository','Change impact','AI Code Assistant','Regression Lab','Fix Studio','History','Project settings']){await page.getByRole('complementary',{name:'Project sections'}).getByRole('button',{name:section,exact:true}).click();expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),section+' at '+width).toBeTruthy();if([1440,768,390].includes(width))await page.screenshot({path:screenshotDirectory+'/'+section.toLowerCase().replaceAll(' ','-')+'-'+width+'.png',fullPage:true,animations:'disabled'});}}
 await page.getByRole('button',{name:'Profile'}).click();await page.getByRole('button',{name:'Settings',exact:true}).click();await page.getByRole('button',{name:'Save settings'}).click();
 await page.setViewportSize({width:390,height:844});expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();await page.screenshot({path:testInfo.outputPath('workspace-mobile.png'),fullPage:true,animations:'disabled'});
 expect((await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa']).analyze()).violations).toEqual([]);
 await page.screenshot({path:screenshotDirectory+'/settings-dark-mobile.png',fullPage:true,animations:'disabled'});
 await page.setViewportSize({width:1440,height:1000});
 for(const section of ['Overview','Import repository','Change impact','AI Code Assistant','Regression Lab','Fix Studio','History','Project settings']){await page.getByRole('complementary',{name:'Project sections'}).getByRole('button',{name:section,exact:true}).click();await page.screenshot({path:screenshotDirectory+'/'+section.toLowerCase().replaceAll(' ','-')+'-dark-1440.png',fullPage:true,animations:'disabled'});if(['Fix Studio','AI Code Assistant','Regression Lab'].includes(section))expect((await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa']).analyze()).violations).toEqual([]);}
 await page.getByRole('link',{name:/Browser verification/}).click();await page.getByRole('button',{name:'Project settings',exact:true}).click();await page.getByText('Delete this project',{exact:true}).click();await page.getByLabel('Project name to confirm deletion').fill('Browser verification');await page.getByRole('button',{name:'Permanently delete project'}).click();await expect(page.getByRole('heading',{name:'Projects',exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Profile'}).click();await page.getByRole('button',{name:'Sign out'}).click();await expect(page.getByRole('heading',{name:'Sign in to CodePulse'})).toBeVisible();
 expect(errors).toEqual([]);
});

test('authentication controls, responsive forms and contrast',async({page})=>{
 test.setTimeout(180000);
 for(const route of ['login','register']){await page.goto('/'+route);for(const provider of ['Google','GitHub'])await expect(page.getByRole('button',{name:provider,exact:true})).toBeVisible();await expect(page.getByLabel('Email address',{exact:true})).toHaveCount(0);await expect(page.getByLabel('Password',{exact:true})).toHaveCount(0);
 for(const width of [1920,1440,1280,1024,768,390,360]){await page.setViewportSize({width,height:1000});expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();await page.screenshot({path:screenshotDirectory+'/'+route+'-'+width+'.png',fullPage:true,animations:'disabled'});}
 expect((await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa']).analyze()).violations).toEqual([]);await page.getByRole('button',{name:'Choose appearance'}).click();await page.getByRole('menuitem',{name:/Dark/}).click();
 const colors=await page.locator('body').evaluate(el=>[getComputedStyle(el).color,getComputedStyle(el).backgroundColor]);
 const luminance=(color:string)=>{const rgb=color.match(/\d+/g)!.slice(0,3).map(Number).map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4;});return rgb[0]*.2126+rgb[1]*.7152+rgb[2]*.0722;};const light=colors.map(luminance).sort((a,b)=>a-b);expect((light[1]+.05)/(light[0]+.05)).toBeGreaterThanOrEqual(4.5);
 await page.screenshot({path:screenshotDirectory+'/'+route+'-dark-360.png',fullPage:true,animations:'disabled'});expect((await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa']).analyze()).violations).toEqual([]);await page.getByRole('button',{name:'Choose appearance'}).click();await page.getByRole('menuitem',{name:/Light/}).click();}
});

test('features and demo remain usable at every supported viewport',async({page})=>{test.setTimeout(180000);for(const route of ['features','demo']){await page.goto('/'+route);if(route==='demo'){await page.getByRole('button',{name:'Analyze example',exact:true}).click();await expect(page.getByRole('heading',{name:'Change Impact Analysis'})).toBeVisible();}for(const width of [1920,1440,1280,1024,768,390,360]){await page.setViewportSize({width,height:1000});const overflow=await page.evaluate(()=>({scrollWidth:document.documentElement.scrollWidth,innerWidth,offenders:[...document.querySelectorAll('*')].filter(element=>{const rect=element.getBoundingClientRect();return rect.right>innerWidth+1||rect.left< -1}).slice(0,8).map(element=>({tag:element.tagName,className:(element as HTMLElement).className,right:Math.round(element.getBoundingClientRect().right),left:Math.round(element.getBoundingClientRect().left)}))}));expect(overflow.scrollWidth<=overflow.innerWidth,route+' at '+width+' '+JSON.stringify(overflow)).toBeTruthy();if([1440,768,390].includes(width))await page.screenshot({path:screenshotDirectory+'/'+route+'-'+width+'.png',fullPage:true,animations:'disabled'});}}});
