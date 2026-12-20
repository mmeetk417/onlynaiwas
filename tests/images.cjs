const {chromium,_electron}=require('playwright')
const assert=require('node:assert/strict')
const path=require('node:path')
const fs=require('node:fs')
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
  let hits=0
  if(!app)await p.route('**/api/original/**',async r=>{
   hits++
   if(hits===1)return r.fulfill({status:503,body:'temporarily busy',contentType:'text/html'})
   if(hits===2)return r.fulfill({status:200,body:'incomplete',contentType:'image/png'})
   return r.continue()
  })
  await p.locator('.tile .make').first().click()
  await p.locator('.stage .controls small').first().waitFor()
  if(!app){assert.equal(hits,3);await p.unroute('**/api/original/**')}
  const content=()=>p.locator('canvas').evaluate(c=>c.getContext('2d').getImageData(0,0,c.width,c.height).data.some((v,i)=>i%4===3&&v))
  assert(await content())
  await p.getByText('加字',{exact:true}).click()
  await p.getByPlaceholder('输入文字').fill('看得见啦')
  await p.locator('.stickers button').first().click()
  await p.locator('.layers .row').nth(1).waitFor()
  if(app){
   await app.evaluate(({dialog},target)=>{dialog.showSaveDialog=async()=>({canceled:false,filePath:target})},path.resolve('tests/out/repaired-desktop.png'))
   await p.getByRole('button',{name:'导出',exact:true}).click()
   await p.getByText('已保存',{exact:true}).waitFor()
   assert.equal(fs.readFileSync('tests/out/repaired-desktop.png').subarray(1,4).toString(),'PNG')
   await p.screenshot({path:'tests/out/installed.png'})
  }else{
   const download=p.waitForEvent('download')
   await p.getByRole('button',{name:'导出',exact:true}).click()
   await (await download).saveAs('tests/out/repaired-edge.png')
   await p.screenshot({path:'tests/out/studio.png'})
   const first=await p.locator('canvas').evaluate(c=>c.toDataURL())
   await p.route('**/api/original/**',r=>r.fulfill({status:404,contentType:'application/json',body:'{}'}))
   await p.locator('.picker button').nth(4).click()
   await p.locator('.toast').filter({hasText:'已下架'}).waitFor()
   assert.equal(await p.locator('canvas').evaluate(c=>c.toDataURL()),first)
   await p.unroute('**/api/original/**')
  }
  await p.getByText('奶娃表情包',{exact:true}).first().click()
  await p.locator('.moods').getByText('GIF',{exact:true}).click()
  await p.locator('.tile .pic b').first().waitFor()
  await p.locator('.tile:has(.pic b) .make').first().click()
  await p.locator('.frames button').first().waitFor()
  assert(await content())
  await p.getByText('预览',{exact:true}).click()
  await p.locator('.pop img.full').waitFor({timeout:60000})
  assert(await p.locator('.pop img.full').evaluate(async i=>{await i.decode();return !!i.naturalWidth}))
  assert.deepEqual(unexpected,[])
  console.log(app?'installed client OK':'Edge 503, invalid bytes, 404 and retry OK','gallery, editor, PNG, GIF preview passed')
 }finally{if(app)await app.close();if(browser)await browser.close()}
}
main().catch(e=>{console.log(e.message.slice(0,480));process.exitCode=1})
