import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import path from 'node:path'
import { after, before, test } from 'node:test'
import { chromium } from 'playwright-core'

const root = process.env.MODELGUARD_WEB_URL || 'http://127.0.0.1:5173'
const screenshots = path.resolve(process.env.MODELGUARD_SCREENSHOTS || '../reports/generated/day05/screenshots')
const executablePath = process.env.MODELGUARD_BROWSER || (process.platform === 'win32' ? 'C:/Program Files/Google/Chrome/Application/chrome.exe' : undefined)
const routes = [
  ['/', 'Operations Overview', 'overview', 'Model Performance Over Time'],
  ['/live', 'Live Monitor', 'live-monitor', 'Prediction Records'],
  ['/drift', 'Drift Intelligence', 'drift-intelligence', 'Distribution Explorer'],
  ['/models', 'Model Registry', 'model-registry', 'Registered Models'],
  ['/retraining', 'Retraining', 'retraining', 'Shadow Deployment'],
  ['/explain', 'Explainable AI', 'explainable-ai', 'Local Explanation'],
  ['/health', 'System Health', 'system-health', 'Process Metrics']
]
let browser
before(async () => {
  browser = await chromium.launch({ executablePath, headless: true })
  await mkdir(screenshots, { recursive: true })
})
after(async () => { await browser?.close() })

test('all seven API-connected routes render and fit desktop and mobile', async () => {
  const page = await browser.newPage()
  const errors = []
  page.on('pageerror', e => errors.push(e.message))
  for (const [width,height] of [[1366,768],[1920,1080],[390,844]]) {
    await page.setViewportSize({width,height})
    for (const [url,title,name,section] of routes) {
      const response = await page.goto(root+url)
      assert.equal(response.status(),200)
      await page.getByRole('heading',{name:title,exact:true}).waitFor()
      await page.getByRole('heading',{name:section,exact:true}).waitFor()
      await page.waitForFunction(() => ![...document.querySelectorAll('main .placeholder')].some(node => node.textContent.includes('Loading data')))
      assert.equal(await page.locator('main .placeholder.error').count(),0,url)
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),url)
      await page.evaluate(() => document.fonts.ready)
      assert.ok(await page.evaluate(() => [...document.fonts].some(f => f.family === 'Inter' && f.status === 'loaded')))
      await page.screenshot({path:path.join(screenshots,name+'-'+width+'.png'),fullPage:true})
    }
  }
  await page.getByRole('button',{name:'Toggle navigation'}).click()
  await page.getByRole('link',{name:'Overview',exact:true}).click()
  await page.getByRole('heading',{name:'Operations Overview',exact:true}).waitFor()
  assert.deepEqual(errors,[])
  await page.close()
})

test('actual simulation controls, chart evidence and explainability', async () => {
  const page = await browser.newPage({ viewport: {width:1366,height:768} })
  await page.goto(root+'/live')
  await page.getByLabel('Scenario',{exact:true}).selectOption('natural')
  await page.getByLabel('Seconds between batches').selectOption('0.35')
  const start = page.waitForResponse(r=>r.url().endsWith('/api/simulation/start') && r.request().method()==='POST')
  await page.getByRole('button',{name:'Start replay'}).click()
  assert.equal((await start).status(),202)
  await page.getByRole('button',{name:'Stop',exact:true}).waitFor()
  await page.waitForFunction(()=>Number(document.querySelector('progress')?.value)>=3,{},{timeout:30000})
  await page.waitForFunction(()=>document.querySelector('.table-scroll tbody tr')!==null)
  await page.getByRole('button',{name:'Stop',exact:true}).click()
  await page.waitForFunction(()=>document.querySelector('.progress-row')?.textContent.includes('Stopped'))
  await page.getByLabel('Model version',{exact:true}).fill('999')
  await page.getByText('No matching records').first().waitFor()
  await page.getByRole('link',{name:'Drift Intelligence'}).click()
  await page.getByLabel('Feature',{exact:true}).waitFor()
  await page.getByLabel('Feature',{exact:true}).locator('option[value=age]').waitFor({state:'attached'})
  const options = await page.getByLabel('Feature',{exact:true}).locator('option').allTextContents()
  assert.ok(options.some(option => option.toLowerCase() === 'age'))
  await page.getByLabel('Feature',{exact:true}).selectOption('age')
  await page.getByRole('img',{name:'Reference % and Incoming % distribution'}).waitFor()
  await page.getByRole('link',{name:'Explainable AI'}).click()
  await page.getByLabel('Registered version').selectOption('2')
  await page.getByLabel('Age',{exact:true}).fill('41')
  const explanation = page.waitForResponse(r=>r.url().endsWith('/api/explanations/local') && r.request().method()==='POST',{timeout:60000})
  await page.getByRole('button',{name:'Generate SHAP explanation'}).click()
  const response = await explanation
  assert.equal(response.status(),200,await response.text())
  await page.getByRole('img',{name:'Signed local SHAP contribution chart'}).waitFor({timeout:30000})
  assert.equal(await page.getByRole('columnheader',{name:'Signed contribution'}).count(),1)
  await page.screenshot({path:path.join(screenshots,'explainable-ai-local.png'),fullPage:true})
  await page.close()
})

test('backend failure recovers and rollback confirmation is reversible', async () => {
  const page = await browser.newPage({ viewport: {width:1366,height:768} })
  await page.route('**/api/overview',route=>route.fulfill({status:503,contentType:'application/json',body:'{"detail":"Backend unavailable"}'}))
  await page.goto(root+'/')
  await page.getByRole('alert').filter({hasText:'Backend unavailable'}).waitFor()
  await page.unroute('**/api/overview')
  await page.getByRole('button',{name:'Retry'}).first().click()
  await page.getByText('Predictions processed').waitFor()
  await page.getByRole('link',{name:'Model Registry'}).click()
  await page.getByLabel('Inspect version').selectOption('2')
  await page.getByLabel('Reason',{exact:true}).fill('Browser confirmation verification')
  await page.getByRole('button',{name:'Review rollback'}).click()
  await page.getByRole('alertdialog').waitFor()
  await page.getByRole('button',{name:'Cancel',exact:true}).click()
  assert.equal(await page.getByRole('alertdialog').count(),0)
  await page.getByLabel('Inspect version').selectOption('3')
  assert.ok(await page.getByRole('button',{name:'Review rollback'}).isDisabled())
  await page.getByRole('link',{name:'Live Monitor'}).click()
  await page.getByText('Experimental, opt-in evaluation.',{exact:false}).waitFor()
  await page.close()
})
