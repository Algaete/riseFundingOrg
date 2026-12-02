import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import i18n, { setInterfaceLanguage } from '@/i18n'
import { FundingExplorerPage } from './funding-discovery-pages'
import { fundingDiscoveryApi, type FundingExplorerPage as ExplorerResponse } from './funding-discovery-api'

it.each(['es', 'en'] as const)('shows reviewed deadlines and bounded amounts consistently in %s', async language => {
  await setInterfaceLanguage(language)
  const base = { id: 'rolling', slug: 'rolling', title: 'Rolling', summary: null, sourceName: 'Official',
    sourceUrl: 'https://example.invalid/fund', lastVerifiedAtUtc: null, minimumAmount: null,
    maximumAmount: 2500, currency: 'EUR', closeDate: null, classification: null, deadlineType: 2 }
  const items: ExplorerResponse['items'] = [base,
    { ...base, id: 'exact', title: 'Exact', deadlineType: 1, deadlinePrecision: 2,
      closeDate: '2026-12-15', closeAtUtc: '2026-12-15T17:00:00Z', deadlineTimeZoneId: 'America/Santiago', minimumAmount: 100, maximumAmount: null },
    { ...base, id: 'unknown', title: 'Unknown', maximumAmount: null, deadlineType: 0 }]
  const catalogs = vi.spyOn(fundingDiscoveryApi, 'catalogs').mockResolvedValue({ countries: [], regions: [],
    fundingCategories: [], fundingTypes: [], organizationTypes: [], languages: [], currencies: [] })
  const search = vi.spyOn(fundingDiscoveryApi, 'search').mockResolvedValue({ items, totalCount: 3, page: 1, pageSize: 20 })
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const view = render(<MemoryRouter><QueryClientProvider client={client}><FundingExplorerPage /></QueryClientProvider></MemoryRouter>)
  try {
    await screen.findByRole('heading', { name: 'Rolling' })
    const [rolling, exact, unknown] = screen.getAllByRole('article').map(element => within(element))
    expect(rolling.getByText(language === 'es' ? /^Hasta.*2.500/ : /^Up to.*2,500/)).toBeVisible()
    expect(rolling.getByText(language === 'es' ? /Recepción continua/ : /Rolling applications/)).toBeVisible()
    expect(exact.getByText(language === 'es' ? /^Desde.*100/ : /^From.*100/)).toBeVisible()
    expect(exact.getByText(/14:00.*America\/Santiago/)).toBeVisible()
    expect(unknown.getByText(i18n.t('fundingCatalog.noAmount'))).toBeVisible()
    expect(unknown.getByText(new RegExp(i18n.t('fundingCatalog.noDate')))).toBeVisible()
  } finally { view.unmount(); client.clear(); catalogs.mockRestore(); search.mockRestore() }
})
