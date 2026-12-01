import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import { chromium } from 'playwright-core'

const base = process.env.MODELGUARD_WEB_URL || 'http://127.0.0.1:8080'
const shots = process.env.MODELGUARD_SCREENSHOTS || '../reports/generated/day06/screenshots'
const executablePath = process.env.MODELGUARD_BROWSER || (process.platform === 'win32' ? 'C:/Program Files/Google/Chrome/Application/chrome.exe' : undefined)
const browser = await chromium.launch({ executablePath })
const pages = [
  ['/', 'Operations Overview'], ['/live', 'Live Monitor'], ['/drift', 'Drift Intelligence'],
  ['/models', 'Model Registry'], ['/retraining', 'Retraining'],
  ['/explain', 'Explainable AI'], ['/health', 'System Health']
]
try {
  await mkdir(shots, { recursive: true })
  const page = await browser.newPage({ viewport: { width: 1366, height: 768 } })
  const errors = []
  page.on('pageerror', error => errors.push(error.message))
  page.on('console', message => {
    if (message.type() === 'error') errors.push(message.text())
  })
  for (const [route, title] of pages) {
    assert.equal((await page.goto(base + route)).status(), 200)
    if (route === '/drift') assert.equal((await page.reload()).status(), 200)
    await page.getByRole('heading', { level: 1, name: title, exact: true }).waitFor()
    await page.getByText('System operational', { exact: true }).waitFor()
    await page.waitForFunction(() => !document.querySelector('main .spin'))
    assert.equal(await page.locator('main .placeholder.error').count(), 0)
    if (route === '/') await page.locator('main .recharts-surface').first().waitFor()
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
    await page.evaluate(() => document.fonts.ready)
    assert.ok(await page.evaluate(() => [...document.fonts].some(f => f.family === 'Inter' && f.status === 'loaded')))
    await page.screenshot({ path: shots + '/' + title.toLowerCase().replaceAll(' ', '-') + '.png' })
  }
  await page.setViewportSize({ width: 390, height: 844 })
  await page.getByRole('button', { name: 'Toggle navigation' }).click()
  await page.getByRole('link', { name: 'Overview', exact: true }).click()
  await page.getByRole('heading', { level: 1, name: 'Operations Overview' }).waitFor()
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  await page.screenshot({ path: shots + '/overview-mobile.png' })
  assert.deepEqual(errors, [])
  console.log('Seven container routes, nested refresh, bundled font and responsive navigation passed')
} finally {
  await browser.close()
}
