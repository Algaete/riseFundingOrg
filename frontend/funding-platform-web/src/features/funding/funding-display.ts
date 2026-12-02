import i18n from '@/i18n'
import { formatDateValue, formatMoneyValue } from '@/i18n/formats'
import type { FundingOpportunityListItem } from './funding-opportunities-api'

type FundingDeadline = Pick<FundingOpportunityListItem, 'closeDate' | 'deadlineType' | 'deadlinePrecision' | 'closeAtUtc' | 'deadlineTimeZoneId'>
type FundingAmount = Pick<FundingOpportunityListItem, 'minimumAmount' | 'maximumAmount' | 'currency'>

function parseDate(value: string) {
  return /^\d{4}-\d{2}-\d{2}$/.test(value)
    ? new Date(`${value}T12:00:00Z`)
    : new Date(value)
}

export function formatDate(value: string | null) {
  if (!value) return i18n.t('fundingCatalog.noDate')
  const date = parseDate(value)
  if (Number.isNaN(date.getTime())) return i18n.t('fundingCatalog.invalidDate')
  return formatDateValue(value, {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  })
}

export function formatDeadline(item: FundingDeadline) {
  if (item.deadlineType === 2) return i18n.t('fundingCatalog.rollingIntake')
  if (item.deadlinePrecision === 2 && item.closeAtUtc && item.deadlineTimeZoneId) {
    const formatted = formatDateValue(item.closeAtUtc, { dateStyle: 'medium', timeStyle: 'short', hourCycle: 'h23', timeZone: item.deadlineTimeZoneId })
    if (formatted !== i18n.t('formats.invalidDate')) return `${formatted} (${item.deadlineTimeZoneId})`
  }
  return formatDate(item.closeDate)
}

export function formatAmount(opportunity: FundingAmount) {
  const { minimumAmount, maximumAmount, currency } = opportunity
  const missing = i18n.t('fundingCatalog.noAmount')
  const minimum = formatMoneyValue(minimumAmount, currency, missing)
  const maximum = formatMoneyValue(maximumAmount, currency, missing)
  if (minimum !== missing && maximum !== missing) return `${minimum} – ${maximum}`
  if (maximum !== missing) return i18n.t('fundingCatalog.upTo', { amount: maximum })
  if (minimum !== missing) return i18n.t('fundingCatalog.fromAmount', { amount: minimum })
  return missing
}

