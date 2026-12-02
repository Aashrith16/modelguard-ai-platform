import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import { chromium } from 'playwright-core'

const root = new URL(process.env.MODELGUARD_DEMO_URL ?? 'http://127.0.0.1:15180')
const shots = process.env.MODELGUARD_DEMO_SCREENSHOTS
const browser = await chromium.launch({
  executablePath: process.env.MODELGUARD_BROWSER ??
    (process.platform === 'win32' ? 'C:/Program Files/Google/Chrome/Application/chrome.exe' : undefined),
})
const page = await browser.newPage({ viewport: { width: 1366, height: 900 } })
const unexpected = []
const errors = []
await page.route('**/*', route => {
  const request = route.request()
  const url = new URL(request.url())
  if (url.origin !== root.origin || url.pathname.startsWith('/api') || request.method() !== 'GET') {
    unexpected.push(url.pathname)
    return route.abort()
  }
  return route.continue()
})
page.on('pageerror', error => errors.push(error.message))
const routes = [
  ['/', 'Operations Overview', 'Day 7 · Final evaluation'],
  ['/live', 'Live Monitor', 'Recorded Replay'],
  ['/drift', 'Drift Intelligence', 'Feature Statistics'],
  ['/models', 'Model Registry', 'Registered Models'],
  ['/retraining', 'Retraining', 'Champion–Challenger Gates'],
  ['/explain', 'Explainable AI', 'Local Explanation'],
  ['/health', 'System Health', 'Static Demo Availability'],
]
try {
  if (shots) await mkdir(shots, { recursive: true })
  for (const [path, title, section] of routes) {
    assert.equal((await page.goto(new URL(path, root).href)).status(), 200)
    assert.equal((await page.reload()).status(), 200)
    await page.getByRole('heading', { level: 1, name: title, exact: true }).waitFor()
    await page.getByRole('heading', { name: section, exact: true }).waitFor()
    await page.waitForFunction(() => !document.querySelector('main .spin'))
    assert.equal(await page.locator('main .placeholder.error').count(), 0)
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
    if (path === '/') {
      for (const metric of ['0.2180','0.2441','0.1412','0.1960','0.4980','0.6187','0.6295']) {
        await page.getByText(metric, { exact: true }).waitFor()
      }
    }
    if (path === '/live') {
      await page.getByLabel('Playback speed').selectOption('4')
      await page.getByRole('button', { name: 'Start playback' }).click()
      await page.getByText(/^Batch 2 of /).waitFor()
      await page.getByRole('button', { name: 'Pause' }).click()
      await page.getByLabel('Recorded batch').selectOption('0')
      await page.getByText(/^Batch 1 of /).waitFor()
      const filter = page.getByLabel('Recorded model')
      await filter.selectOption({ index: 1 })
      assert.notEqual(await filter.inputValue(), '')
    }
    if (path === '/drift') {
      for (const scenario of ['Stable','Natural','Gradual','Sudden','Categorical','Quality']) {
        assert.ok((await page.getByLabel('Replay run').locator('option').allTextContents())
          .some(text => text.startsWith(scenario)))
      }
      await page.getByLabel('Feature', { exact: true }).selectOption('pdays')
      await page.getByText(/999 is the dataset sentinel/).waitFor()
    }
    if (path === '/models') {
      assert.equal(await page.getByRole('button', { name: /rollback/i }).count(), 0)
      await page.getByLabel('Comparison version').selectOption('2')
    }
    if (path === '/retraining') {
      assert.equal(await page.getByRole('button', { name: 'Request retraining' }).isDisabled(), true)
      assert.equal(await page.getByRole('button', { name: 'Start diagnostic shadow' }).count(), 0)
    }
    if (path === '/explain') {
      await page.getByLabel('Recorded explanation').selectOption('2')
      await page.getByRole('img', { name: 'Signed local SHAP contribution chart' }).waitFor()
      assert.equal(await page.getByRole('button', { name: 'Generate SHAP explanation' }).count(), 0)
    }
    if (shots) {
      await page.evaluate(() => document.fonts.ready)
      await page.screenshot({path:shots+'/'+(path.slice(1)||'overview')+'.png',fullPage:true})
    }
  }
  await page.setViewportSize({ width: 390, height: 844 })
  await page.getByRole('button', { name: 'Toggle navigation' }).click()
  await page.getByRole('link', { name: 'Overview', exact: true }).click()
  await page.getByRole('heading', { name: 'Day 7 · Final evaluation' }).waitFor()
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  if (shots) await page.screenshot({path:shots+'/overview-mobile.png'})
  assert.deepEqual(errors, [])
  assert.deepEqual(unexpected, [])
  console.log('Seven static routes, reloads, recorded controls, mobile layout, and zero API or external requests passed.')
} finally {
  await browser.close()
}
