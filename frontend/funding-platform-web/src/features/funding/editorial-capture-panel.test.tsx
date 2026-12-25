import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { focusManager, onlineManager, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { vi, type MockInstance } from 'vitest'
import { setInterfaceLanguage } from '@/i18n'
import { editorialOpportunity } from '@/test/fixtures/editorial-workspace'
import { editorialCaptureApi, type CaptureView } from './editorial-capture-api'
import { EditorialCapturePanel } from './editorial-capture-panel'

const item = editorialOpportunity()
let view: CaptureView
let client: QueryClient
let get: MockInstance<typeof editorialCaptureApi.get>

async function advance(milliseconds = 0) {
  await act(async () => { await vi.advanceTimersByTimeAsync(milliseconds) })
}

async function open() {
  render(<QueryClientProvider client={client}><EditorialCapturePanel item={item}
    sourceUrl={item.sourceUrl!} countries={[]} disabled={false} hasDraft={false} onChange={vi.fn()} />
  </QueryClientProvider>)
  await advance()
}

beforeEach(() => {
  vi.useFakeTimers()
  vi.setSystemTime(new Date('2026-12-23T12:00:00Z'))
  focusManager.setFocused(true)
  client = new QueryClient({ defaultOptions: { queries: { gcTime: Infinity } } })
  view = { available: true, maximumRunUsd: 0.1, monthlyBudgetUsd: 1, stale: false,
    canCloseStalled: false, sourceText: null, report: null,
    job: { jobId: 'a4f4157a-b9ac-40e0-9a30-ab9b35d25cd2', opportunityId: item.opportunityId,
      baseETag: item.eTag, sourceUrl: item.sourceUrl!, scope: 'Current grant',
      applicantCountry: null, projectCountry: null, status: 'captureQueued',
      createdAtUtc: new Date().toISOString(), updatedAtUtc: new Date().toISOString(),
      workflowSha256: null, reservedUsd: null, costUsdUpperEstimate: null, reused: false, errorCode: null } }
  get = vi.spyOn(editorialCaptureApi, 'get').mockImplementation(async () => structuredClone(view))
})

afterEach(() => {
  cleanup()
  client.clear()
  focusManager.setFocused(undefined)
  onlineManager.setOnline(true)
  vi.restoreAllMocks()
  vi.useRealTimers()
})

test('stops a stuck phase after two minutes and manual refresh makes only one read', async () => {
  await open()
  await advance(120_000)
  expect(screen.getByText(/La actualización automática se pausó/)).toBeVisible()
  const reads = get.mock.calls.length
  expect(reads).toBeGreaterThan(1)
  expect(reads).toBeLessThanOrEqual(41)
  await advance(30 * 60_000)
  expect(get).toHaveBeenCalledTimes(reads)
  focusManager.setFocused(false)
  onlineManager.setOnline(false)
  await advance(1_000)
  focusManager.setFocused(true)
  onlineManager.setOnline(true)
  await advance()
  expect(get).toHaveBeenCalledTimes(reads)
  fireEvent.click(screen.getByRole('button', { name: 'Actualizar estado' }))
  await advance()
  expect(get).toHaveBeenCalledTimes(reads + 1)
  await advance(60_000)
  expect(get).toHaveBeenCalledTimes(reads + 1)
})

test('processing and a language change do not extend the pending capture window', async () => {
  await open()
  await advance(90_000)
  view.job!.status = 'captureProcessing'
  await advance(3_000)
  await act(() => setInterfaceLanguage('en'))
  await advance(27_000)
  expect(screen.getByText(/Automatic updates paused after two minutes/)).toBeVisible()
  const reads = get.mock.calls.length
  await advance(60_000)
  expect(get).toHaveBeenCalledTimes(reads)
})

test('explicit AI approval starts a new bounded phase without replaying the approval', async () => {
  const approve = vi.spyOn(editorialCaptureApi, 'approve').mockImplementation(async () => {
    view.job!.status = 'aiQueued'
  })
  await open()
  await advance(120_000)
  view.job!.status = 'ready'
  view.job!.workflowSha256 = 'a'.repeat(64)
  fireEvent.click(screen.getByRole('button', { name: 'Actualizar estado' }))
  await advance()
  fireEvent.click(screen.getByRole('button', { name: /^Autorizar análisis de IA/ }))
  await advance()
  const reads = get.mock.calls.length
  await advance(3_000)
  expect(get).toHaveBeenCalledTimes(reads + 1)
  expect(approve).toHaveBeenCalledTimes(1)
  await advance(117_000)
  expect(screen.getByText(/La actualización automática se pausó/)).toBeVisible()
  const stopped = get.mock.calls.length
  await advance(120_000)
  expect(get).toHaveBeenCalledTimes(stopped)
  expect(approve).toHaveBeenCalledTimes(1)
})

test.each(['stale', 'expired', 'source', 'version', 'failed', 'error'] as const)(
  'does not keep polling after %s', async reason => {
    await open()
    if (reason === 'stale') view.stale = true
    if (reason === 'expired') view.available = false
    if (reason === 'source') view.job!.sourceUrl += '/changed'
    if (reason === 'version') view.job!.baseETag = '"0000000000000000"'
    if (reason === 'failed') view.job!.status = 'failed'
    if (reason === 'error') get.mockRejectedValue(new Error('Unavailable'))
    await advance(3_000)
    const reads = get.mock.calls.length
    await advance(10 * 60_000)
    expect(get).toHaveBeenCalledTimes(reads)
    if (reason === 'error') expect(screen.getByRole('alert')).toHaveTextContent('No fue posible consultar la captura')
  },
)

test('a different pending job receives its own window and a completed read ends tracking', async () => {
  await open()
  await advance(120_000)
  view.job!.jobId = 'c0f819c7-938e-4644-bfa7-f02a6f7ff717'
  fireEvent.click(screen.getByRole('button', { name: 'Actualizar estado' }))
  await advance()
  expect(screen.queryByText(/La actualización automática se pausó/)).not.toBeInTheDocument()
  const reads = get.mock.calls.length
  await advance(3_000)
  expect(get).toHaveBeenCalledTimes(reads + 1)
  view.job!.status = 'completed'
  await advance(3_000)
  const completed = get.mock.calls.length
  await advance(10 * 60_000)
  expect(get).toHaveBeenCalledTimes(completed)
})
