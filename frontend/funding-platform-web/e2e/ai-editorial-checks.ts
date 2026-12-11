import { expect, test, type Page } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { mockEditorial } from './editorial-checks'
import { editorialOpportunity } from '../src/test/fixtures/editorial-workspace'
import { english, fits } from './workspace-checks'

export function registerAiEditorialTests(accessibility: (page: Page) => Promise<void>) {
  for (const width of [390, 1280]) {
    test(`AI editorial report imports, saves, reloads and retains uncertainty at ${width}px`, async ({ page }, info) => {
      await mockEditorial(page, 0)
      await page.setViewportSize({ width, height: 1000 })
      let item = editorialOpportunity({ publicationStatus: 0 })
      let writes = 0
      await page.route('**/api/v1/admin/funding-opportunities/' + item.opportunityId, async route => {
        if (route.request().method() === 'GET') return route.fulfill({ json: item })
        expect(route.request().method()).toBe('PUT')
        expect(route.request().headers()['if-match']).toBe(item.eTag)
        expect(route.request().headers()['idempotency-key']).toMatch(/^[0-9a-f-]{36}$/i)
        const body = route.request().postDataJSON()
        expect(body.aiReview.report.fields.projectCountryEligible.status).toBe('hold')
        expect(body.aiReview.report.fields.applicantCountryEligible.value).toBe(false)
        expect(body.countryIds).toEqual(item.countryIds)
        expect(body.geographicScope).toBe(item.geographicScope)
        expect(body.maximumAmount).toBe(item.maximumAmount)
        writes++
        const now = '2026-12-06T20:00:00Z'
        item = { ...item, updatedAtUtc: now, contentVersion: 4, eTag: '"0000000000000004"', evidence: [{
          evidenceId: 'review-evidence', fieldPath: '/editorialAiReview', valueJson: JSON.stringify(body.aiReview), extractionMethod: 1,
          evidenceText: 'Imported advisory', sourceLocator: item.sourceUrl, confidence: null, isSelected: true, isManualLock: true,
          createdByUserId: '33333333-3333-3333-3333-333333333333', createdAtUtc: now,
        }] }
        return route.fulfill({ json: { entityId: item.opportunityId, publicationStatus: 0, contentVersion: 4, eTag: item.eTag, wasReplay: false, code: 'updated' } })
      })
      await page.goto('/admin/funding/' + item.opportunityId)
      const panel = page.locator('#revision-ia')
      const report = JSON.parse(readFileSync('../../database/Evaluation/editorial-review.synthetic.json', 'utf8'))
      if (width === 1280) report.origin = 'editorial-extraction'
      await panel.getByLabel('Cargar informe JSON (máximo 750 KB)').setInputFiles({ name: 'review.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(report)) })
      await expect(panel.getByText(width === 1280 ? /Informe de extracción solicitado por un editor/ : /Resultado importado de ensayos de IA/)).toBeVisible()
      await expect(panel.getByRole('heading', { name: 'País de registro de la organización · ES' })).toBeVisible()
      await expect(panel.getByRole('heading', { name: 'País de ejecución del proyecto · KE' })).toBeVisible()
      await panel.getByLabel('Decisión editorial').nth(4).selectOption('reviewed')
      await panel.getByLabel('Notas de revisión').fill('Revisar la lista externa para Kenia; no acredita elegibilidad de la ONG.')
      await panel.locator('summary').nth(3).click()
      await expect(panel.locator('section').nth(3).getByText('🧪 Synthetic review only.', { exact: false }).first()).toBeVisible()
      await fits(page)
      await accessibility(page)
      await panel.screenshot({ path: info.outputPath(`ai-review-es-${width}.png`) })
      await panel.evaluate(element => window.scrollTo(0, window.scrollY + element.getBoundingClientRect().top - 90))
      await page.screenshot({ path: info.outputPath(`ai-review-viewport-${width}.png`) })
      await page.getByRole('button', { name: 'Guardar cambios', exact: true }).click()
      await expect(panel.getByRole('status').filter({ hasText: 'Revisión guardada junto a la ficha' })).toBeVisible()
      expect(writes).toBe(1)
      await page.reload()
      await expect(panel.getByLabel('Notas de revisión')).toHaveValue('Revisar la lista externa para Kenia; no acredita elegibilidad de la ONG.')
      await expect(panel.getByRole('button', { name: 'Continuar revisión' })).toBeEnabled()
      await english(page)
      await expect(panel.getByRole('heading', { name: 'Project implementation country · KE' })).toBeVisible()
      await expect(panel.getByText('Clarification required', { exact: true })).toBeVisible()
      await page.getByRole('combobox', { name: 'Change theme', exact: true }).selectOption('dark')
      await fits(page)
      await accessibility(page)
      await panel.screenshot({ path: info.outputPath(`ai-review-en-dark-${width}.png`) })
      item = { ...item, updatedAtUtc: '2026-12-06T21:00:00Z', contentVersion: 5, eTag: '"0000000000000005"' }
      await page.reload()
      await expect(panel.getByRole('alert')).toContainText('The source or record has changed')
      await expect(panel.getByRole('button', { name: 'Continue review' })).toBeDisabled()
      expect(writes).toBe(1)
    })
  }
}
