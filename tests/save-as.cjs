const { _electron } = require('playwright')
const path = require('path')
const fs = require('fs')
const assert = require('node:assert/strict')
;(async()=>{
  const app = await _electron.launch({executablePath:path.resolve(process.argv[2]),args:['--user-data-dir='+path.resolve('.cache','test-installed')]})
  try {
    const p=await app.firstWindow()
    p.setDefaultTimeout(14000)
    const target=path.resolve('tests/out/desktop-save.png')
    // Only replace the interactive choice of a test path. Exercise the packaged IPC and actual file write.
    await app.evaluate(({dialog},filePath)=>{
      dialog.showSaveDialog=async()=>({canceled:false,filePath})
    },target)
    await p.locator('.avatar').click()
    await p.getByText('继续编辑',{exact:true}).first().click()
    await p.locator('select.push').selectOption('png')
    await p.getByText('导出',{exact:true}).click()
    await p.getByText('已保存',{exact:true}).waitFor()
    assert.equal(fs.readFileSync(target).subarray(1,4).toString(),'PNG')
    console.log('Installed persistence and save-as IPC passed')
  }finally{await app.close()}
})().catch(e=>{console.log(e.message.slice(0,350));process.exitCode=1})
