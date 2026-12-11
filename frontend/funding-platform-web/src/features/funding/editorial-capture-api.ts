import { apiClient } from '@/api/http-client'
import type { AiReport } from './funding-ai-review'

export const editorialCaptureEnabled = import.meta.env.VITE_EDITORIAL_CAPTURE_ENABLED === 'true'
export type CaptureStatus = 'captureQueued' | 'captureProcessing' | 'ready' | 'aiQueued' | 'aiProcessing' | 'completed' | 'failed' | 'uncertain' | 'cancelled'
export interface CaptureJob {
  jobId: string; opportunityId: string; sourceUrl: string; baseETag: string; scope: string
  applicantCountry: string | null; projectCountry: string | null; status: CaptureStatus
  createdAtUtc: string; updatedAtUtc: string; workflowSha256: string | null
  reservedUsd: string | null; costUsdUpperEstimate: string | null; reused: boolean; errorCode: string | null
}
export interface CaptureView {
  available: boolean; maximumRunUsd: number; monthlyBudgetUsd: number; job: CaptureJob | null
  stale: boolean; canCloseStalled: boolean; sourceText: string | null; report: AiReport | null
}
const path = (id: string) => `/admin/funding-opportunities/${id}/source-capture`
export const editorialCaptureApi = {
  get: (id: string, signal?: AbortSignal) => apiClient.request<CaptureView>(path(id), { signal }),
  start: (id: string, eTag: string, data: { requestId: string; scope: string; applicantCountry: string | null; projectCountry: string | null }) =>
    apiClient.request(path(id), { method: 'POST', headers: { 'If-Match': eTag }, body: data }),
  approve: (id: string, job: string, eTag: string, workflowSha256: string) =>
    apiClient.request(`${path(id)}/${job}/approve`, { method: 'POST', headers: { 'If-Match': eTag }, body: { workflowSha256 } }),
  dispatch: (id: string, job: string, eTag: string) =>
    apiClient.request(`${path(id)}/${job}/dispatch`, { method: 'POST', headers: { 'If-Match': eTag } }),
  close: (id: string, job: string) => apiClient.request(`${path(id)}/${job}/close`, { method: 'POST' }),
}
