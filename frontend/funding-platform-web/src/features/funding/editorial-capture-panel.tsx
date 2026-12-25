import { useEffect, useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { ApiError } from '@/api/http-client'
import { Button } from '@/components/ui/button'
import type { CatalogOption } from '@/features/organizations/organization-api'
import { catalogLanguage, catalogName } from '@/i18n/catalog-labels'
import type { AdminFundingOpportunityDetail } from './admin-funding-api'
import { editorialCaptureApi, type CaptureStatus } from './editorial-capture-api'
import { parseAiReport, type AiReview } from './funding-ai-review'

const active: CaptureStatus[] = ['captureQueued', 'captureProcessing', 'ready', 'aiQueued', 'aiProcessing']
const pending: CaptureStatus[] = ['captureQueued', 'captureProcessing', 'aiQueued', 'aiProcessing']
const pollingWindowMs = 2 * 60_000
const knownErrors = ['capture-stale', 'capture-daily-limit', 'capture-monthly-limit', 'capture-disabled', 'capture-already-active', 'capture-plan-changed', 'capture-paid-attempt-uncertain', 'capture-stopped'] as const
type CaptureError = typeof knownErrors[number] | 'generic'
const errorCode = (code: string | undefined): CaptureError => knownErrors.find(value => value === code) ?? 'generic'

export function EditorialCapturePanel({ item, sourceUrl, countries, disabled, hasDraft, onChange }: {
  item: AdminFundingOpportunityDetail; sourceUrl: string; countries: CatalogOption<number>[]
  disabled: boolean; hasDraft: boolean; onChange: (review: AiReview) => void
}) {
  const { t, i18n } = useTranslation()
  const queryClient = useQueryClient()
  const [scope, setScope] = useState(item.title)
  const [applicant, setApplicant] = useState('')
  const [project, setProject] = useState('')
  const [error, setError] = useState<CaptureError | null>(null)
  const [pollingPaused, setPollingPaused] = useState(false)
  const requestId = useRef<string | null>(null)
  const key = ['editorial-capture', item.opportunityId, item.eTag]
  const query = useQuery({ queryKey: key, queryFn: ({ signal }) => editorialCaptureApi.get(item.opportunityId, signal),
    retry: false, refetchOnWindowFocus: false, refetchOnReconnect: false,
    refetchIntervalInBackground: false,
    refetchInterval: q => {
      const view = q.state.data
      const current = view?.job
      return !pollingPaused && q.state.status !== 'error' && view?.available && !view.stale &&
        current && pending.includes(current.status) && current.baseETag === item.eTag &&
        current.sourceUrl === sourceUrl ? 3000 : false
    } })
  const data = query.data
  const job = data?.job
  const sourceChanged = sourceUrl !== item.sourceUrl
  const stale = !!data?.stale || !!job && (job.baseETag !== item.eTag || job.sourceUrl !== sourceUrl)
  // Queued → processing stays within one window. Approving AI starts a separate
  // phase; language changes and manual reads never renew a pending phase.
  const trackingKey = job && pending.includes(job.status)
    ? `${item.opportunityId}:${job.jobId}:${job.status.startsWith('ai') ? 'ai' : 'capture'}`
    : null
  useEffect(() => {
    setPollingPaused(false)
    if (!trackingKey) return
    const timer = window.setTimeout(() => setPollingPaused(true), pollingWindowMs)
    return () => window.clearTimeout(timer)
  }, [trackingKey])
  const setFailure = (cause: unknown) => {
    const code = cause instanceof ApiError ? cause.problem.type?.split('/').pop() : undefined
    setError(errorCode(code))
  }
  const mutation = useMutation({ mutationFn: async (action: 'capture' | 'approve' | 'dispatch' | 'close') => {
    setError(null)
    if (action === 'capture') {
      requestId.current ??= crypto.randomUUID()
      await editorialCaptureApi.start(item.opportunityId, item.eTag, { requestId: requestId.current, scope: scope.trim(), applicantCountry: applicant || null, projectCountry: project || null })
    } else if (job) {
      if (action === 'approve' && job.workflowSha256) await editorialCaptureApi.approve(item.opportunityId, job.jobId, item.eTag, job.workflowSha256)
      if (action === 'dispatch') await editorialCaptureApi.dispatch(item.opportunityId, job.jobId, item.eTag)
      if (action === 'close') await editorialCaptureApi.close(item.opportunityId, job.jobId)
    }
  }, onSuccess: () => { requestId.current = null }, onError: setFailure,
  onSettled: () => queryClient.invalidateQueries({ queryKey: ['editorial-capture', item.opportunityId] }) })
  const blocked = disabled || mutation.isPending
  const dollars = (amount: number | string) => `US$ ${Number(amount).toLocaleString(i18n.language, { minimumFractionDigits: 2, maximumFractionDigits: 6 })}`
  async function loadReport() {
    if (!data?.report || !job || stale || hasDraft) return
    try {
      const report = await parseAiReport(JSON.stringify(data.report), sourceUrl)
      onChange({ report, opportunityId: item.opportunityId, baseETag: job.baseETag, note: '',
        decisions: Object.fromEntries(Object.keys(report.fields).map(name => [name, 'pending'])) })
    } catch { setError('generic') }
  }
  if (query.isPending) return <p role="status" className="text-sm">{t('adminFunding.capture.loading')}</p>
  if (query.isError && !data) return <div role="alert" className="space-y-2 text-sm"><p>{t('adminFunding.capture.readError')}</p><Button type="button" variant="outline" onClick={() => void query.refetch()}>{t('adminFunding.capture.refresh')}</Button></div>
  if (!data) return null
  if (!data.available && !job) return <p className="text-sm text-muted-foreground">{t('adminFunding.capture.disabled')}</p>
  return <section aria-labelledby="capture-title" className="min-w-0 space-y-4 rounded-xl border bg-muted/30 p-4">
    <h3 id="capture-title" className="font-semibold">{t('adminFunding.capture.title')}</h3>
    <p className="text-sm text-muted-foreground">{t('adminFunding.capture.help')}</p>
    <p className="break-words text-sm [overflow-wrap:anywhere]">{item.sourceUrl}</p>
    {!data.available && <p role="status" className="text-sm">{t('adminFunding.capture.disabled')}</p>}
    {sourceChanged && <p role="alert" className="text-sm">{t('adminFunding.capture.saveSource')}</p>}
    {(!job || !active.includes(job.status)) && data.available && <>
      <label className="block text-sm font-medium">{t('adminFunding.capture.scope')}
        <textarea className="mt-1 min-h-20 w-full rounded-md border bg-background p-2 font-normal" maxLength={500} value={scope} disabled={blocked} onChange={e => { setScope(e.target.value); requestId.current = null }} />
      </label>
      <div className="grid min-w-0 gap-3 sm:grid-cols-2">{(['applicant', 'project'] as const).map(dimension => <label key={dimension} className="block min-w-0 text-sm font-medium">{t(`adminFunding.capture.${dimension}`)}
        <select className="mt-1 block w-full min-w-0 rounded-md border bg-background p-2 font-normal" value={dimension === 'applicant' ? applicant : project} disabled={blocked}
          onChange={e => { (dimension === 'applicant' ? setApplicant : setProject)(e.target.value); requestId.current = null }}>
          <option value="">{t('adminFunding.capture.noCountry')}</option>
          {countries.map(country => <option key={country.code} value={country.code} lang={catalogLanguage('countries', country)}>{catalogName('countries', country)}</option>)}
        </select>
      </label>)}</div>
      <Button type="button" disabled={blocked || sourceChanged || !scope.trim() || !item.sourceUrl} onClick={() => mutation.mutate('capture')}>{t('adminFunding.capture.start')}</Button>
    </>}
    {job && <div className="space-y-3">
      <p role="status" className="text-sm font-semibold">{t(`adminFunding.capture.status.${job.status}`)}</p>
      {pollingPaused && pending.includes(job.status) && data.available && !stale &&
        <p role="status" className="text-sm">{t('adminFunding.capture.pollingPaused')}</p>}
      <p className="text-sm">{job.scope}</p>
      {job.applicantCountry && <p className="text-sm">{t('adminFunding.capture.applicant')}: {job.applicantCountry}</p>}
      {job.projectCountry && <p className="text-sm">{t('adminFunding.capture.project')}: {job.projectCountry}</p>}
      {stale && <p role="alert" className="text-sm">{t('adminFunding.capture.stale')}</p>}
      {job.reused && <p className="text-sm">{t('adminFunding.capture.reused')}</p>}
      {job.errorCode && <p role="alert" className="text-sm">{t(`adminFunding.capture.errors.${errorCode(job.errorCode)}`)}</p>}
      {data.sourceText && <details className="text-sm"><summary className="cursor-pointer font-medium">{t('adminFunding.capture.preview')}</summary>
        <pre tabIndex={0} role="region" aria-label={t('adminFunding.capture.preview')} className="mt-2 max-h-80 overflow-auto whitespace-pre-wrap break-words rounded-lg border bg-background p-3 font-sans [overflow-wrap:anywhere] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">{data.sourceText}</pre>
      </details>}
      {job.status === 'ready' && <>
        <p className="text-sm">{t('adminFunding.capture.budget', { maximum: dollars(data.maximumRunUsd), monthly: dollars(data.monthlyBudgetUsd) })}</p>
        <Button type="button" disabled={blocked || stale || !data.available || !job.workflowSha256} onClick={() => mutation.mutate('approve')}>{t('adminFunding.capture.approve', { maximum: dollars(data.maximumRunUsd) })}</Button>
      </>}
      {job.status === 'completed' && data.report && <>
        {hasDraft && <p className="text-sm">{t('adminFunding.capture.existingDraft')}</p>}
        <Button type="button" disabled={blocked || stale || hasDraft} onClick={() => void loadReport()}>{t('adminFunding.capture.useReport')}</Button>
        <p className="text-sm text-muted-foreground">{t('adminFunding.capture.reviewOnly')}</p>
      </>}
      <div className="flex flex-wrap gap-2">
        <Button type="button" variant="outline" disabled={query.isFetching} onClick={() => void query.refetch()}>{t('adminFunding.capture.refresh')}</Button>
        {(job.status === 'captureQueued' || job.status === 'aiQueued') && <Button type="button" variant="outline" disabled={blocked || !data.available || stale} onClick={() => mutation.mutate('dispatch')}>{t('adminFunding.capture.redispatch')}</Button>}
        {(['captureQueued', 'aiQueued', 'ready'].includes(job.status) || data.canCloseStalled) && <Button type="button" variant="outline" disabled={blocked} onClick={() => mutation.mutate('close')}>{t(data.canCloseStalled ? 'adminFunding.capture.closeStalled' : 'adminFunding.capture.close')}</Button>}
      </div>
    </div>}
    {query.isError && data && <p role="alert" className="text-sm">{t('adminFunding.capture.readError')}</p>}
    {error && <p role="alert" className="text-sm">{t(`adminFunding.capture.errors.${error}`)}</p>}
  </section>
}
