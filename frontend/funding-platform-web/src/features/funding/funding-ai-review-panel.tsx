import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import type { AdminFundingOpportunityDetail } from './admin-funding-api'
import { aiEvidencePath, aiFieldNames, aiReportSchema, parseAiReport, type AiReview, type AiDecision } from './funding-ai-review'
import { editorialCaptureEnabled } from './editorial-capture-api'
import { EditorialCapturePanel } from './editorial-capture-panel'
import type { CatalogOption } from '@/features/organizations/organization-api'

export function FundingAiReviewPanel({ item, sourceUrl, draft, onChange, disabled, countries = [] }: {
  item: AdminFundingOpportunityDetail; sourceUrl: string; draft?: AiReview
  onChange: (review: AiReview | undefined) => void; disabled: boolean
  countries?: CatalogOption<number>[]
}) {
  const { t } = useTranslation()
  const [error, setError] = useState(false)
  const [loading, setLoading] = useState(false)
  const sequence = useRef(0)
  const saved = (item.evidence ?? []).find(e => e.fieldPath === aiEvidencePath && e.isSelected)
  let previous: AiReview | undefined
  try {
    const parsed = saved ? JSON.parse(saved.valueJson) as AiReview : undefined
    if (parsed && aiReportSchema.safeParse(parsed.report).success) previous = parsed
  } catch { /* Historical corrupt metadata must not break the editor. */ }
  const review = draft ?? previous
  const stale = !!previous && (previous.report.sourceUrl !== sourceUrl || new Date(item.updatedAtUtc).getTime() > new Date(saved!.createdAtUtc).getTime())
  const mismatch = !!draft && (draft.baseETag !== item.eTag || draft.report.sourceUrl !== sourceUrl)
  const display = (value: unknown) => value === null ? t('adminFunding.ai.noValue') : typeof value === 'boolean' ? t(value ? 'adminFunding.ai.admitted' : 'adminFunding.ai.excluded') : String(value)

  async function load(file: File | undefined) {
    const attempt = ++sequence.current
    setError(false)
    if (!file) return
    setLoading(true)
    try {
      if (file.size > 750000) throw new Error('too-large')
      const report = await parseAiReport(await file.text(), sourceUrl)
      if (attempt !== sequence.current) return
      onChange({ report, opportunityId: item.opportunityId, baseETag: item.eTag, note: '', decisions: Object.fromEntries(Object.keys(report.fields).map(n => [n, 'pending'])) })
    } catch { if (attempt === sequence.current) setError(true) }
    finally { if (attempt === sequence.current) setLoading(false) }
  }

  return <Card id="revision-ia">
    <CardHeader><CardTitle>{t('adminFunding.ai.title')}</CardTitle></CardHeader>
    <CardContent className="min-w-0 space-y-4">
      <p className="text-sm text-muted-foreground">{t('adminFunding.ai.help')}</p>
      {editorialCaptureEnabled && <EditorialCapturePanel item={item} sourceUrl={sourceUrl} countries={countries} disabled={disabled} hasDraft={!!draft} onChange={onChange} />}
      <label className="block space-y-2 text-sm font-semibold">{t('adminFunding.ai.upload')}
        <input className="block w-full min-w-0 text-sm" type="file" accept=".json,application/json" disabled={disabled || loading} onChange={e => { void load(e.target.files?.[0]); e.target.value = '' }} />
      </label>
      {loading && <p role="status">{t('adminFunding.ai.loading')}</p>}
      {error && <p role="alert">{t('adminFunding.ai.invalid')}</p>}
      {(stale || mismatch) && <p role="alert" className="rounded-lg border border-amber-400 p-3 text-sm">{t('adminFunding.ai.stale')}</p>}
      {review && <>
        <p className="rounded-lg bg-muted p-3 text-sm">{t(review.report.origin === 'editorial-extraction' ? 'adminFunding.ai.extractionAdvisory' : 'adminFunding.ai.advisory')}</p>
        <div className="space-y-2 break-words text-sm [overflow-wrap:anywhere]">
          <p><strong>{t('adminFunding.ai.scope')}:</strong> {review.report.requestedScope}</p>
          <a href={review.report.sourceUrl} target="_blank" rel="noopener noreferrer" className="underline">{t('adminFunding.ai.source')}: {review.report.sourceUrl}</a>
          <p>{t('adminFunding.ai.case')}: {review.report.caseId}</p>
        </div>
        {aiFieldNames.map(name => {
          const f = review.report.fields[name]
          if (!f) return null
          const country = name === 'applicantCountryEligible' ? review.report.geographyContext.applicantCountry : name === 'projectCountryEligible' ? review.report.geographyContext.projectCountry : undefined
          const current = name === 'cashMax' ? item.maximumAmount : name === 'currency' ? item.currency : name === 'closeDate' ? item.closeDate : null
          return <section aria-labelledby={`ai-${name}`} className="min-w-0 space-y-3 rounded-xl border p-4" key={name}>
            <h3 id={`ai-${name}`} className="font-semibold">{t(`adminFunding.ai.fields.${name}`)}{country ? ` · ${country}` : ''}</h3>
            <p className="text-sm"><strong>{t(`adminFunding.ai.status.${f.status}`)}</strong> · {display(f.value)}</p>
            {!country && <p className="text-sm text-muted-foreground">{t('adminFunding.ai.current')}: {display(current)}</p>}
            {country && <p className="text-sm text-muted-foreground">{t('adminFunding.ai.geography')}</p>}
            <details className="text-sm"><summary className="cursor-pointer font-medium">{t('adminFunding.ai.evidence', { count: f.claims.length })}</summary>
              <div className="mt-3 space-y-4">{f.claims.map((c, index) => <div className="min-w-0 space-y-2 border-l-2 pl-3 [overflow-wrap:anywhere]" key={index}>
                <p><strong>{display(c.value)}</strong> · {t(`adminFunding.ai.scopes.${c.scope}`)} · {t(`adminFunding.ai.orders.${c.order}`)}</p>
                <p>{c.reason}</p>
                {c.conditions.length > 0 && <ul className="list-disc pl-5">{c.conditions.map((condition, i) => <li key={i}>{condition}</li>)}</ul>}
                {c.citations.map(cite => <blockquote className="whitespace-pre-wrap rounded bg-muted p-3" key={cite.id}>{cite.quote}<footer className="mt-2 text-xs text-muted-foreground">{cite.segmentId} · {cite.start}–{cite.end}</footer></blockquote>)}
              </div>)}</div>
            </details>
            <label className="block text-sm font-medium">{t('adminFunding.ai.decision')}
              <select className="mt-1 block w-full rounded-md border bg-background p-2" value={review.decisions[name] ?? 'pending'} disabled={!draft || disabled || mismatch} onChange={e => onChange({ ...review, decisions: { ...review.decisions, [name]: e.target.value as AiDecision } })}>
                {(['pending', 'reviewed', 'rejected'] as const).map(d => <option key={d} value={d}>{t(`adminFunding.ai.decisions.${d}`)}</option>)}
              </select>
            </label>
          </section>
        })}
        <label className="block text-sm font-semibold">{t('adminFunding.ai.notes')}
          <textarea className="mt-1 block min-h-24 w-full rounded-md border bg-background p-3 font-normal" maxLength={2000} disabled={!draft || disabled || mismatch} value={review.note} onChange={e => onChange({ ...review, note: e.target.value })} />
        </label>
        <p role="status" className="text-sm">{t(draft ? 'adminFunding.ai.unsaved' : 'adminFunding.ai.saved')}</p>
        {draft ? <Button type="button" variant="outline" disabled={disabled} onClick={() => { sequence.current++; onChange(undefined) }}>{t('adminFunding.ai.discard')}</Button>
          : <Button type="button" variant="outline" disabled={disabled || stale} onClick={() => onChange({ ...review, baseETag: item.eTag })}>{t('adminFunding.ai.continue')}</Button>}
      </>}
    </CardContent>
  </Card>
}
