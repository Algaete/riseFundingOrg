import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { mockEditorial } from './editorial-checks'
import { english, fits } from './workspace-checks'
import { editorialOpportunity } from '../src/test/fixtures/editorial-workspace'
import type { CaptureJob, CaptureView } from '../src/features/funding/editorial-capture-api'

// Run with VITE_EDITORIAL_CAPTURE_ENABLED=true. Every backend call is synthetic.
for (const width of [320, 1280]) {
  test(`HTML capture requires explicit AI approval and manual editorial use at ${width}px`, async ({ page }, info) => {
    const unexpected: string[] = []
    await page.route('**/api/v1/**', route => { unexpected.push(route.request().url()); return route.abort('blockedbyclient') })
    await mockEditorial(page, 0)
    const item = editorialOpportunity({ publicationStatus: 0 })
    const report = JSON.parse(readFileSync('../../database/Evaluation/editorial-review.synthetic.json', 'utf8'))
    report.origin = 'editorial-extraction'
    const path = '**/api/v1/admin/funding-opportunities/' + item.opportunityId + '/source-capture'
    let job: CaptureJob | null = null
    let approvals = 0
    let captures = 0
    let stale = false
    let completed = false
    await page.route(path, route => {
      if (route.request().method() === 'GET') return route.fulfill({ json: {
        available: true, maximumRunUsd: 0.1, monthlyBudgetUsd: 1, job, stale, canCloseStalled: false,
        sourceText: job ? 'Synthetic source text. <script>window.captureXss=true</script> Review this grant.' + '\nLong source paragraph for keyboard reading.\n'.repeat(40) : null,
        report: completed ? report : null,
      } satisfies CaptureView })
      expect(route.request().method()).toBe('POST')
      expect(route.request().headers()['if-match']).toBe(item.eTag)
      const body = route.request().postDataJSON()
      expect(body.requestId).toMatch(/^[0-9a-f-]{36}$/)
      expect(body.scope).toBe('Current grant only')
      expect(body.applicantCountry).toBe('CL')
      expect(body.projectCountry).toBeNull()
      captures++
      job = { jobId: body.requestId, opportunityId: item.opportunityId, sourceUrl: item.sourceUrl, baseETag: item.eTag,
        scope: body.scope, applicantCountry: 'CL', projectCountry: null, status: 'ready',
        createdAtUtc: new Date().toISOString(), updatedAtUtc: new Date().toISOString(), workflowSha256: 'a'.repeat(64),
        reservedUsd: '0.04', costUsdUpperEstimate: null, reused: false, errorCode: null }
      return route.fulfill({ status: 202, json: { jobId: job.jobId } })
    })
    await page.route(path + '/*/approve', route => {
      expect(route.request().method()).toBe('POST')
      expect(route.request().headers()['if-match']).toBe(item.eTag)
      expect(route.request().postDataJSON()).toEqual({ workflowSha256: 'a'.repeat(64) })
      approvals++
      job = { ...job!, status: 'completed', costUsdUpperEstimate: '0.002' }
      completed = true
      return route.fulfill({ status: 202, json: { jobId: job.jobId } })
    })
    await page.setViewportSize({ width, height: 960 })
    await page.goto('/admin/funding/' + item.opportunityId)
    const capture = page.getByRole('region', { name: 'Capturar fuente oficial' })
    await capture.getByRole('textbox').fill('Current grant only')
    await capture.getByRole('combobox').first().selectOption('CL')
    await capture.getByRole('button', { name: 'Capturar página, sin gasto de IA' }).click()
    await expect(capture.getByText('Texto listo para revisar', { exact: true })).toBeVisible()
    await capture.getByText('Ver el texto capturado', { exact: true }).click()
    await expect(capture.locator('pre')).toContainText('<script>')
    await page.keyboard.press('Tab')
    await expect(capture.locator('pre')).toBeFocused()
    await page.keyboard.press('End')
    await expect.poll(() => capture.locator('pre').evaluate(element => element.scrollTop)).toBeGreaterThan(0)
    await page.keyboard.press('Home')
    await expect.poll(() => capture.locator('pre').evaluate(element => element.scrollTop)).toBe(0)
    expect(await page.evaluate(() => Object.hasOwn(window, 'captureXss'))).toBe(false)
    expect(approvals).toBe(0)
    await fits(page)
    await page.evaluate(async () => {
      await Promise.all(document.getAnimations().filter(a => a.effect?.getComputedTiming().iterations !== Infinity).map(a => a.finished.catch(() => undefined)))
    })
    expect((await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze()).violations).toEqual([])
    await capture.screenshot({ path: info.outputPath(`capture-ready-es-${width}.png`) })
    await capture.getByRole('button', { name: /^Autorizar análisis de IA/ }).click()
    await expect(capture.getByText('Informe listo para revisión', { exact: true })).toBeVisible()
    expect(approvals).toBe(1)
    expect(captures).toBe(1)
    await expect(page.getByLabel('Monto máximo', { exact: true })).toHaveValue(String(item.maximumAmount))
    await capture.getByRole('button', { name: 'Usar informe en la revisión' }).click()
    const review = page.locator('#revision-ia')
    await expect(review.getByLabel('Notas de revisión')).toBeVisible()
    await expect(review.getByRole('status').filter({ hasText: 'Revisión sin guardar.' })).toBeVisible()
    await english(page)
    await page.getByRole('combobox', { name: 'Change theme', exact: true }).selectOption('dark')
    const englishCapture = page.getByRole('region', { name: 'Capture official source' })
    await expect(englishCapture.getByRole('button', { name: 'Use report in the review' })).toBeDisabled()
    await fits(page)
    await page.evaluate(async () => {
      await Promise.all(document.getAnimations().filter(a => a.effect?.getComputedTiming().iterations !== Infinity).map(a => a.finished.catch(() => undefined)))
    })
    expect((await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze()).violations).toEqual([])
    await englishCapture.screenshot({ path: info.outputPath(`capture-completed-en-dark-${width}.png`) })
    stale = true
    await englishCapture.getByRole('button', { name: 'Refresh status' }).click()
    await expect(englishCapture.getByRole('alert')).toContainText('record or its source changed')
    expect(unexpected).toEqual([])
    expect(approvals).toBe(1)
  })
}

test('pending capture polling pauses and manual refresh remains a single read', async ({ page }) => {
  const unexpected: string[] = []
  await page.route('**/api/v1/**', route => { unexpected.push(route.request().url()); return route.abort('blockedbyclient') })
  await mockEditorial(page, 0)
  const item = editorialOpportunity({ publicationStatus: 0 })
  let reads = 0
  let writes = 0
  await page.route('**/api/v1/admin/funding-opportunities/' + item.opportunityId + '/source-capture', route => {
    if (route.request().method() !== 'GET') {
      writes++
      return route.abort('blockedbyclient')
    }
    reads++
    return route.fulfill({ json: {
      available: true, maximumRunUsd: 0.1, monthlyBudgetUsd: 1,
      stale: false, canCloseStalled: false, sourceText: null, report: null,
      job: { jobId: 'a4f4157a-b9ac-40e0-9a30-ab9b35d25cd2', opportunityId: item.opportunityId,
        sourceUrl: item.sourceUrl, baseETag: item.eTag, scope: 'Pending synthetic capture',
        applicantCountry: null, projectCountry: null, status: 'captureQueued',
        createdAtUtc: new Date().toISOString(), updatedAtUtc: new Date().toISOString(),
        workflowSha256: null, reservedUsd: null, costUsdUpperEstimate: null, reused: false, errorCode: null },
    } satisfies CaptureView })
  })
  await page.clock.install()
  await page.setViewportSize({ width: 320, height: 960 })
  await page.goto('/admin/funding/' + item.opportunityId)
  const capture = page.getByRole('region', { name: 'Capturar fuente oficial' })
  await expect(capture.getByText('Captura en cola', { exact: true })).toBeVisible()
  await page.clock.pauseAt(await page.evaluate(() => Date.now() + 1_000))
  await page.clock.runFor(120_000)
  await expect(capture.getByText(/La actualización automática se pausó/)).toBeVisible()
  const paused = reads
  expect(paused).toBeGreaterThan(1)
  await page.clock.runFor(30 * 60_000)
  expect(reads).toBe(paused)
  await capture.getByRole('button', { name: 'Actualizar estado' }).click()
  await expect.poll(() => reads).toBe(paused + 1)
  await page.clock.runFor(60_000)
  expect(reads).toBe(paused + 1)
  expect(writes).toBe(0)
  expect(unexpected).toEqual([])
  await fits(page)
})
