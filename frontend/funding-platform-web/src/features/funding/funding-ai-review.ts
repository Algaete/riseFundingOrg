import { z } from 'zod'

const hash = z.string().regex(/^[a-f0-9]{64}$/)
const value = z.union([z.boolean(), z.string().max(32), z.number().int().min(0).max(1e12)])
const citation = z.strictObject({
  id: z.string().regex(/^e[a-f0-9]{16}$/), segmentId: z.string().min(1).max(100),
  start: z.number().int().min(0), end: z.number().int().positive(),
  quote: z.string().min(1).max(1600), textSha256: hash,
})
const claim = z.strictObject({
  order: z.enum(['forward', 'reverse']), scope: z.enum(['requested', 'other', 'ambiguous']),
  value, reason: z.string().min(1).max(500), conditions: z.array(z.string().min(1).max(1000)).max(6),
  countryCode: z.string().max(100).nullable(), dimension: z.string().max(100).nullable(),
  basis: z.string().max(100).nullable(), role: z.string().max(100).nullable(),
  citations: z.array(citation).min(1).max(8),
})
const field = z.strictObject({
  status: z.enum(['known', 'unknown', 'hold', 'conflict']), value: value.nullable(),
  reason: z.string().min(1).max(100), claims: z.array(claim).max(64),
})
export const aiFieldNames = ['cashMax', 'currency', 'closeDate', 'applicantCountryEligible', 'projectCountryEligible'] as const
export type AiFieldName = typeof aiFieldNames[number]
export const aiReportSchema = z.strictObject({
  schema: z.literal('editorial-ai-report-v1'), origin: z.enum(['offline-evaluation', 'editorial-extraction']), caseId: z.string().min(1).max(100),
  sourceUrl: z.string().max(2000).url().refine(s => { const u = new URL(s); return u.protocol === 'https:' && !u.username && !u.password }),
  sourceSha256: hash, textSha256: hash, planSha256: hash, requestedScope: z.string().min(1).max(500),
  geographyContext: z.strictObject({ applicantCountry: z.string().regex(/^[A-Z]{2}$/).optional(), projectCountry: z.string().regex(/^[A-Z]{2}$/).optional() }),
  segments: z.array(z.strictObject({ id: z.string().min(1).max(100), text: z.string().min(1).max(500000), textSha256: hash })).min(1).max(100),
  fields: z.partialRecord(z.enum(aiFieldNames), field).refine(f => Object.keys(f).length > 0),
})
export type AiReport = z.infer<typeof aiReportSchema>
export type AiDecision = 'pending' | 'reviewed' | 'rejected'
export interface AiReview {
  report: AiReport
  opportunityId: string
  baseETag: string
  decisions: Partial<Record<AiFieldName, AiDecision>>
  note: string
}
export const aiEvidencePath = '/editorialAiReview'

async function sha(text: string) {
  return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text))), n => n.toString(16).padStart(2, '0')).join('')
}

export async function parseAiReport(text: string, sourceUrl: string): Promise<AiReport> {
  if (new TextEncoder().encode(text).length > 750000) throw new Error('report-size')
  const report = aiReportSchema.parse(JSON.parse(text))
  if (report.sourceUrl !== sourceUrl) throw new Error('report-source')
  const segments = new Map<string, typeof report.segments[number]>()
  for (const s of report.segments) {
    if (segments.has(s.id) || await sha(s.text) !== s.textSha256) throw new Error('report-integrity')
    segments.set(s.id, s)
  }
  if (await sha(report.segments.map(s => s.text).join('\n\n')) !== report.textSha256) throw new Error('report-integrity')
  const contextKeys = Object.keys(report.fields).filter(n => n.endsWith('CountryEligible')).map(n => n === 'applicantCountryEligible' ? 'applicantCountry' : 'projectCountry').sort()
  if (JSON.stringify(contextKeys) !== JSON.stringify(Object.keys(report.geographyContext).sort())) throw new Error('report-country')
  for (const [name, f] of Object.entries(report.fields)) {
    if (f.status !== 'known' && f.value !== null) throw new Error('report-value')
    const requested = f.claims.filter(c => c.scope === 'requested')
    if (f.status === 'known' && (f.value === null || f.claims.some(c => c.scope === 'ambiguous') || new Set(requested.map(c => c.order)).size !== 2 || requested.some(c => c.value !== f.value))) throw new Error('report-status')
    for (const c of f.claims) {
      if (name.endsWith('CountryEligible') && c.countryCode !== report.geographyContext[name === 'applicantCountryEligible' ? 'applicantCountry' : 'projectCountry']) throw new Error('report-country')
      if (new Set(c.citations.map(x => x.id)).size !== c.citations.length) throw new Error('report-integrity')
      for (const cite of c.citations) {
        const s = segments.get(cite.segmentId)
        if (!s || cite.textSha256 !== s.textSha256 || cite.end <= cite.start || cite.end - cite.start > 800 || cite.end > Array.from(s.text).length || Array.from(s.text).slice(cite.start, cite.end).join('') !== cite.quote
          || cite.id !== 'e' + (await sha(`${s.id}:${s.textSha256}:${cite.start}:${cite.end}`)).slice(0, 16)) throw new Error('report-integrity')
      }
    }
  }
  return report
}
