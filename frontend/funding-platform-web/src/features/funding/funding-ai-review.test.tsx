/// <reference types="node" />
import { webcrypto } from 'node:crypto'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { vi } from 'vitest'
import reportJson from '../../../../../database/Evaluation/editorial-review.synthetic.json'
import { editorialOpportunity } from '@/test/fixtures/editorial-workspace'
import { aiEvidencePath, parseAiReport, type AiReport, type AiReview } from './funding-ai-review'
import { FundingAiReviewPanel } from './funding-ai-review-panel'

beforeEach(() => vi.stubGlobal('crypto', webcrypto))
afterEach(() => vi.unstubAllGlobals())
const source = reportJson.sourceUrl

test('preserves non-BMP citations, exclusion, uncertainty, conflict and separate countries', async () => {
  const result = await parseAiReport(JSON.stringify(reportJson), source)
  expect(result.fields.applicantCountryEligible?.value).toBe(false)
  expect(result.fields.projectCountryEligible?.status).toBe('hold')
  expect(result.fields.cashMax?.status).toBe('conflict')
  expect(result.fields.closeDate?.value).toBeNull()
  expect(result.geographyContext).toEqual({ applicantCountry: 'ES', projectCountry: 'KE' })
})

test('accepts editorial extraction reports and labels them separately from evaluation results', async () => {
  const report = await parseAiReport(JSON.stringify({ ...reportJson, origin: 'editorial-extraction' }), source)
  expect(report.origin).toBe('editorial-extraction')
  render(<FundingAiReviewPanel item={editorialOpportunity()} sourceUrl={source} draft={{ ...review(), report }} onChange={vi.fn()} disabled={false} />)
  expect(screen.getByText(/Informe de extracción solicitado por un editor/)).toBeVisible()
  expect(screen.queryByText(/Resultado importado de ensayos de IA/)).not.toBeInTheDocument()
})

test.each(['source', 'quote', 'offset', 'country', 'promote', 'extra'])('rejects changed %s before offering a review', async change => {
  const report = structuredClone(reportJson)
  const claim = report.fields.applicantCountryEligible.claims[0]
  if (change === 'source') report.sourceUrl = 'https://other.example/fund'
  if (change === 'quote') claim.citations[0].quote = '<script>invented</script>'
  if (change === 'offset') claim.citations[0].end--
  if (change === 'country') claim.countryCode = 'CL'
  if (change === 'promote') { report.fields.cashMax.status = 'known'; Object.assign(report.fields.cashMax, { value: 1000 }) }
  if (change === 'extra') Object.assign(report, { expectedAnswers: {} })
  await expect(parseAiReport(JSON.stringify(report), source)).rejects.toThrow()
})

function review(): AiReview {
  const item = editorialOpportunity()
  return { report: reportJson as AiReport, opportunityId: item.opportunityId, baseETag: item.eTag,
    decisions: Object.fromEntries(Object.keys(reportJson.fields).map(n => [n, 'pending'])), note: '' }
}

test('records decisions without changing proposed values or geographic scope', () => {
  const onChange = vi.fn()
  render(<FundingAiReviewPanel item={editorialOpportunity()} sourceUrl={source} draft={review()} onChange={onChange} disabled={false} />)
  expect(screen.getByText('País de registro de la organización · ES')).toBeVisible()
  expect(screen.getByText('País de ejecución del proyecto · KE')).toBeVisible()
  fireEvent.change(screen.getAllByLabelText('Decisión editorial')[4], { target: { value: 'reviewed' } })
  const changed = onChange.mock.calls[0][0] as AiReview
  expect(changed.decisions.projectCountryEligible).toBe('reviewed')
  expect(changed.report.fields.projectCountryEligible?.status).toBe('hold')
  expect(changed).not.toHaveProperty('geographicScope')
  expect(screen.getByRole('status')).toHaveTextContent('Revisión sin guardar')
})

test('reloads the persisted review, and marks it stale after a later record update', () => {
  const saved = review(); saved.note = 'Revisar lista externa'
  const item = editorialOpportunity({ sourceUrl: source, updatedAtUtc: '2026-12-06T12:01:00Z', evidence: [{
    evidenceId: 'saved-review', fieldPath: aiEvidencePath, valueJson: JSON.stringify(saved),
    extractionMethod: 1, evidenceText: null, sourceLocator: source, confidence: null,
    isSelected: true, isManualLock: true, createdByUserId: null, createdAtUtc: '2026-12-06T12:00:00Z',
  }] })
  render(<FundingAiReviewPanel item={item} sourceUrl={source} onChange={vi.fn()} disabled={false} />)
  expect(screen.getByLabelText('Notas de revisión')).toHaveValue('Revisar lista externa')
  expect(screen.getByRole('alert')).toHaveTextContent('La fuente o la ficha cambió')
  expect(screen.getByRole('button', { name: 'Continuar revisión' })).toBeDisabled()
})

test('invalid file shows an actionable error without replacing the existing review', async () => {
  const change = vi.fn()
  render(<FundingAiReviewPanel item={editorialOpportunity()} sourceUrl={source} draft={review()} onChange={change} disabled={false} />)
  const file = new File(['{}'], 'bad.json', { type: 'application/json' })
  Object.defineProperty(file, 'text', { value: async () => '{}' })
  fireEvent.change(screen.getByLabelText('Cargar informe JSON (máximo 750 KB)'), { target: { files: [file] } })
  await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('No se pudo cargar'))
  expect(change).not.toHaveBeenCalled()
})
