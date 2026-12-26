const {chromium,_electron}=require('playwright')
const assert=require('node:assert/strict')
const path=require('node:path')
const mode=process.argv[2]
async function main(){
 const app=mode?await _electron.launch({executablePath:path.resolve(mode),args:['--user-data-dir='+path.resolve('.cache','asset-smoke')]}):null
 const browser=app?null:await chromium.launch({channel:'msedge'})
 try{
  const p=app?await app.firstWindow():await browser.newPage({viewport:{width:1380,height:910},acceptDownloads:true})
  p.setDefaultTimeout(14000)
  const unexpected=[]
  p.on('pageerror',e=>unexpected.push(e.message))
  p.on('dialog',d=>d.accept())
  p.on('response',r=>{if(r.status()>=400&&r.url().includes('/thumb/'))unexpected.push(r.status())})
  if(!app)await p.goto("http://127.0.0.1:18080/")
  await p.locator('.tile img').first().waitFor()
  const initial=await p.evaluate(async()=>{
   const r=await fetch('/api/browse')
   const {list,count}=await r.json()
   const urls=list.flatMap(x=>['/api/thumb/'+x.id]).concat((await (await fetch('/api/me')).json()).stickers.map(x=>'/api/thumb/'+x.id))
   const results=await Promise.all(urls.map(async url=>{const r=await fetch(url,{cache:'no-store'});return r.ok&&(await r.blob()).size>0}))
   return {count,reads:results.length,ok:results.every(Boolean)}
  })
  assert(initial.ok)
  console.log('catalog',initial)
  await p.getByText('静态图',{exact:true}).click()
  await p.waitForTimeout(650)
  await p.locator('.tile .make').first().click()
  await p.locator('.tool-picker').getByRole('button',{name:'图片动起来'}).click()
  await p.locator('.motion-screen img').evaluate(i=>i.decode())
  let hits=0
  if(!app)await p.route('**/api/original/**',async r=>{
   hits++
   if(hits===1)return r.fulfill({status:503,body:'temporarily busy',contentType:'text/html'})
   if(hits===2)return r.fulfill({status:200,body:'incomplete',contentType:'image/png'})
   return r.continue()
  })
  const other=p.locator('.motion-strip button:not(.selected)').first()
  const next=(await other.locator('img').getAttribute('src')).replace('/thumb/','/original/')
  await other.click()
  await p.waitForFunction(src=>document.querySelector('.motion-screen img').getAttribute('src')===src,next)
  if(!app){assert(hits>=3);await p.unroute('**/api/original/**')}
  await p.locator('.motion-screen img').evaluate(i=>i.decode())
  await p.getByText('奶娃表情包',{exact:true}).first().click()
  await p.locator('.formats').getByText('GIF',{exact:true}).click()
  await p.locator('.tile .pic b').first().waitFor()
  assert.equal(await p.locator('.tile:has(.pic b) .make').count(),0)
  await p.locator('.tile:has(.pic b) .pic').first().click()
  assert.equal(await p.locator('.detail .primary').count(),0)
  await p.locator('.viewer img').evaluate(i=>i.decode())
  assert.deepEqual(unexpected,[])
  console.log(app?'installed client OK':'Edge 503, invalid bytes, and retry OK','gallery, static images, GIF preview passed')
 }finally{if(app)await app.close();if(browser)await browser.close()}
}
main().catch(e=>{console.log(e.message.slice(0,480));process.exitCode=1})
