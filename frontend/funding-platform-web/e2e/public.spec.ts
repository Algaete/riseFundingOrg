import { registerAiEditorialTests } from './ai-editorial-checks'
import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { mockWorkspace, registerWorkspaceLanguageTests } from './workspace-checks'
import { registerProjectEnrichmentTests } from './project-enrichment-checks'
import { registerProjectMapTests } from './project-map-checks'
import { registerFunderWorkspaceTests } from './funder-workspace-checks'
import { registerCollaborationTests } from './collaboration-checks'
import { registerEcosystemTests } from './ecosystem-checks'
import { registerFundingDiscoveryTests } from './funding-discovery-checks'
import { registerDashboardAccountLanguageTests } from './dashboard-account-checks'
import { registerDiscoveryLanguageTests } from './discovery-checks'
import { registerOrganizationFundingLanguageTests } from './organization-funding-checks'
import { registerMatchingNetworkLanguageTests } from './matching-network-checks'
import { registerGapRecommendationTests } from './gap-recommendation-checks'
import { registerPartnerGeographyTests } from './partner-geography-checks'
import { registerTrackingBillingTests } from './tracking-billing-checks'
import { registerCatalogTests } from './catalog-checks'
import { registerCatalogConsumerTests } from './catalog-consumer-checks'
import { registerEditorialTests } from './editorial-checks'
import { registerOperationalTests } from './operations-checks'
import { registerValidationTests } from './validation-checks'
import { registerLazyLanguageTests } from './lazy-language-checks'
import { registerHomeReferenceTests } from './home-reference-checks'
import { registerUnifiedSearchTests } from './unified-search-checks'
import { registerWorldCountryTests } from './world-country-checks'
import { registerEngagementTests } from './engagement-checks'
import { registerOrganizationVerificationTests } from './organization-verification-checks'

const unexpectedApiRequests = new WeakMap<Page, string[]>()

async function useGuestSession(page: Page) {
  const unexpectedRequests: string[] = []
  unexpectedApiRequests.set(page, unexpectedRequests)
  await page.route('**/api/v1/**', async (route) => {
    unexpectedRequests.push(new URL(route.request().url()).pathname)
    await route.abort('blockedbyclient')
  })
  await page.route('**/api/v1/auth/refresh', async (route) => {
    await route.fulfill({
      status: 401,
      contentType: 'application/problem+json',
      body: JSON.stringify({ title: 'Unauthorized', status: 401 }),
    })
  })
  await page.route('**/api/v1/auth/external/providers', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: '[]',
    })
  })
  // Exact, read-only public home dependencies. Any other API call remains blocked below.
  for (const [pattern, data] of [
    ['**/api/v1/stories?*', { items: [], totalCount: 0, page: 1 }],
    ['**/api/v1/marketplace/catalogs', { countries: [], fundingCategories: [], projectTypes: [], sustainableDevelopmentGoals: [], currencies: [] }],
    ['**/api/v1/marketplace/projects?*', { items: [], totalCount: 0, pageNumber: 1, pageSize: 3 }],
    ['**/api/v1/marketplace/project-map?*', { items: [], totalCount: 0, withoutPublicLocationCount: 0, page: 1, pageSize: 100 }],
  ] as const) {
    await page.route(pattern, async route => {
      if (route.request().method() !== 'GET') { unexpectedRequests.push(`${route.request().method()} ${route.request().url()}`); await route.abort('blockedbyclient'); return }
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(data) })
    })
  }
  await page.route('**/api/v1/funding-opportunities?*', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        items: [
          {
            publicId: 'f5b75d2c-4c84-4ca3-91f7-e9c182fdff2c',
            slug: 'oportunidad-e2e',
            title: 'Oportunidad pública E2E',
            summary: 'Convocatoria sintética para verificar el frontend.',
            sponsorName: 'Fundación de prueba',
            currency: 'USD',
            minimumAmount: 10_000,
            maximumAmount: 50_000,
            openDate: null,
            closeDate: null,
            sourceName: 'Fuente sintética E2E',
            sourceUrl: null,
            publishedAtUtc: '2026-09-01T00:00:00Z',
            dataQualityScore: 100,
          },
        ],
        totalCount: 1,
        pageNumber: 1,
        pageSize: 12,
      }),
    })
  })
}

async function expectNoSeriousAccessibilityViolations(page: Page) {
  // Theme changes animate colors. Audit the settled UI, not a transient mix
  // of the previous foreground and the new background.
  await page.evaluate(async () => {
    const finiteAnimations = document.getAnimations().filter(animation =>
      animation.effect?.getComputedTiming().iterations !== Infinity,
    )
    await Promise.all(finiteAnimations.map(animation => animation.finished.catch(() => undefined)))
  })
  const result = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .analyze()

  expect(result.violations).toEqual([])
}

test.beforeEach(async ({ page }) => {
  await useGuestSession(page)
})

test.afterEach(async ({ page }) => {
  expect(unexpectedApiRequests.get(page) ?? []).toEqual([])
  // Missing lazy dependencies otherwise look like valid text to accessibility tools.
  const missing = await page.locator('body').evaluate(body => {
    const untranslated = /^(?:engagement|auth|validation|editorial|editorialValidation|admin\w+|operations|operationalLabels|sourceDocuments|catalogs|tracking|applications|calendar|alerts|billing|matching|network|collaborationFeedback|organizationFunding|fundingCatalog|marketplace|discoveryFeedback|dashboard|account|organization|projects|projectAssets|workspaceFeedback|projectMap|funderWorkspace|collaboration|ecosystem|fundingDiscovery|unifiedSearch)\.[\w.-]+$/
    const walker = document.createTreeWalker(body, NodeFilter.SHOW_TEXT)
    const keys: string[] = []
    while (walker.nextNode()) {
      const text = walker.currentNode.textContent?.trim() ?? ''
      if (untranslated.test(text)) keys.push(text)
    }
    return keys
  })
  expect(missing, 'Visible translation keys reveal missing route resources').toEqual([])
})

registerWorkspaceLanguageTests(expectNoSeriousAccessibilityViolations)
registerEcosystemTests(expectNoSeriousAccessibilityViolations)
registerFundingDiscoveryTests(expectNoSeriousAccessibilityViolations)
registerProjectEnrichmentTests(expectNoSeriousAccessibilityViolations)
registerCollaborationTests(expectNoSeriousAccessibilityViolations)
registerProjectMapTests(expectNoSeriousAccessibilityViolations)
registerFunderWorkspaceTests(expectNoSeriousAccessibilityViolations)
registerDashboardAccountLanguageTests(expectNoSeriousAccessibilityViolations)
registerDiscoveryLanguageTests(expectNoSeriousAccessibilityViolations)
registerOrganizationFundingLanguageTests(expectNoSeriousAccessibilityViolations)
registerMatchingNetworkLanguageTests(expectNoSeriousAccessibilityViolations)
registerGapRecommendationTests(expectNoSeriousAccessibilityViolations)
registerPartnerGeographyTests(expectNoSeriousAccessibilityViolations)
registerTrackingBillingTests(expectNoSeriousAccessibilityViolations)
registerCatalogTests(expectNoSeriousAccessibilityViolations)
registerCatalogConsumerTests(expectNoSeriousAccessibilityViolations)
registerEditorialTests(expectNoSeriousAccessibilityViolations)
registerAiEditorialTests(expectNoSeriousAccessibilityViolations)
registerOperationalTests(expectNoSeriousAccessibilityViolations)
registerValidationTests(expectNoSeriousAccessibilityViolations)
registerLazyLanguageTests(expectNoSeriousAccessibilityViolations)
registerHomeReferenceTests(expectNoSeriousAccessibilityViolations)
registerUnifiedSearchTests(expectNoSeriousAccessibilityViolations)
registerWorldCountryTests(expectNoSeriousAccessibilityViolations)
registerEngagementTests(expectNoSeriousAccessibilityViolations)
registerOrganizationVerificationTests(expectNoSeriousAccessibilityViolations)

test('La guía de negocio requiere una sesión de administración', async ({ page }) => {
  await page.goto('/admin/guide')
  await expect(page).toHaveURL(/\/login$/)
  await expect(page.getByText('Cómo funciona la plataforma')).toHaveCount(0)
  await mockWorkspace(page, { empty: true })
  await page.goto('/admin/guide')
  await expect(page).toHaveURL(/\/dashboard$/)
  await expect(page.getByRole('link', { name: 'Guía de negocio' })).toHaveCount(0)
  await expect(page.getByText('Cómo funciona la plataforma')).toHaveCount(0)
})

test('El enlace vencido permite pedir otro sin volver a registrar a la persona', async ({ page }) => {
  let messages = 0
  await page.route('**/api/v1/auth/verify-email', route => route.fulfill({
    status: 400, contentType: 'application/problem+json',
    json: { type: 'https://fundingplatform.local/problems/invalid-security-token', status: 400 },
  }))
  await page.route('**/api/v1/auth/resend-verification', route => {
    expect(route.request().postDataJSON()).toEqual({ email: 'prueba@example.invalid' })
    messages++
    return route.fulfill({ status: 202, json: { message: 'Internal response' } })
  })
  await page.goto('/verify-email?token=prueba')
  await page.getByRole('button', { name: 'Verificar mi correo' }).click()
  await page.getByText('Solicitar otro enlace').click()
  await expect(page.getByText(/Espera cinco minutos/)).toBeVisible()
  await page.locator('#resend-email').fill('prueba@example.invalid')
  expect(messages).toBe(0)
  await page.getByRole('button', { name: 'Enviar otro enlace' }).click()
  await expect(page.getByText(/Solicitud recibida/)).toBeVisible()
  await page.getByRole('combobox', { name: 'Idioma', exact: true }).selectOption('en')
  await expect(page.getByText(/Request received/)).toBeVisible()
  await expect(page.getByText('Internal response')).toHaveCount(0)
  await page.getByRole('button', { name: 'Back to the form' }).click()
  await expect(page.locator('#resend-email')).toHaveValue('prueba@example.invalid')
  expect(messages).toBe(1)
  await page.getByRole('button', { name: 'Send another link' }).click()
  await expect(page.getByText(/Request received/)).toBeVisible()
  expect(messages).toBe(2)
})

for (const width of [1280, 390]) {
  test(`opening a funding detail from a scrolled list starts at the top at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 })
    const base = { publicId: '11111111-1111-4111-8111-111111111111', slug: 'scroll-fund', title: 'Fondo de navegación',
      summary: 'Convocatoria sintética para comprobar navegación.', sponsorName: 'Entidad de prueba',
      currency: 'USD', minimumAmount: null, maximumAmount: 2500, openDate: null, closeDate: null,
      deadlineType: 2, deadlinePrecision: 0, sourceName: 'Fuente de prueba', sourceUrl: 'https://example.invalid/fund',
      publishedAtUtc: '2026-11-01T12:00:00Z', dataQualityScore: 95 }
    await page.route('**/api/v1/funding-opportunities?*', route => route.fulfill({ json: {
      items: Array.from({ length: 12 }, (_, index) => ({ ...base, publicId: String(index), title: `${base.title} ${index + 1}` })),
      totalCount: 12, pageNumber: 1, pageSize: 12 } }))
    await page.route('**/api/v1/funding-opportunities/scroll-fund*', route => route.fulfill({ json: {
      ...base, description: 'Detalle sintético.', sponsorUrl: null, applicationUrl: null, eligibilityDescription: null,
      requirements: null, objectives: null, requiresCofunding: null, externalId: null,
      lastVerifiedAtUtc: '2026-11-01T12:00:00Z', funders: [] } }))
    await page.goto('/funding')
    const link = page.getByRole('link', { name: 'Ver ficha completa', exact: true }).last()
    await link.scrollIntoViewIfNeeded()
    expect(await page.evaluate(() => window.scrollY)).toBeGreaterThan(300)
    await link.click()
    await expect(page.getByRole('heading', { name: base.title, exact: true })).toBeVisible()
    await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(0)
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  })
}

for (const width of [1280, 390]) {
  test(`SQL resume shows a helpful wait and recovers at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 })
    let release!: () => void
    const ready = new Promise<void>(resolve => { release = resolve })
    let requests = 0
    await page.route('**/api/v1/funding-opportunities?*', async route => {
      requests++
      await ready
      await route.fallback()
    })
    await page.goto('/funding')
    await expect(page.getByText(/no necesitas recargar la página/)).toBeVisible({ timeout: 10_000 })
    await expectNoSeriousAccessibilityViolations(page)
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
    release()
    await expect(page.getByText('Oportunidad pública E2E', { exact: true })).toBeVisible()
    await expect(page.getByText(/no necesitas recargar la página/)).toHaveCount(0)
    expect(requests).toBe(1)
  })
}

test('SQL resume exhaustion offers a single explicit retry', async ({ page }) => {
  let requests = 0
  await page.route('**/api/v1/funding-opportunities?*', async route => {
    requests++
    if (requests > 1) { await route.fallback(); return }
    await route.fulfill({ status: 503, contentType: 'application/problem+json',
      headers: { 'Retry-After': '10', 'Cache-Control': 'no-store' },
      body: JSON.stringify({ status: 503, type: 'https://fundingplatform.local/problems/data-service-unavailable',
        title: 'Servicio temporalmente no disponible', detail: 'Espera unos segundos y vuelve a intentarlo.' }) })
  })
  await page.goto('/funding')
  await expect(page.getByRole('button', { name: 'Reintentar', exact: true })).toBeVisible()
  expect(requests).toBe(1)
  await page.getByRole('button', { name: 'Reintentar', exact: true }).click()
  await expect(page.getByText('Oportunidad pública E2E', { exact: true })).toBeVisible()
  expect(requests).toBe(2)
})

test('publica el inicio y permite navegar al acceso', async ({ page }) => {
  const response = await page.goto('/')

  expect(response?.ok()).toBe(true)
  await expect(
    page.getByRole('heading', {
      level: 1,
      name: 'Conectamos tu causa con oportunidades.',
    }),
  ).toBeVisible()

  await expect(page.getByRole('link', { name: 'Encontrar financiamiento' })).toHaveAttribute('href', '/funding')
  await expect(page.getByRole('link', { name: 'Publicar mi proyecto' })).toHaveAttribute('href', '/register')

  await page.getByRole('link', { name: 'Ingresar' }).click()

  await expect(page).toHaveURL(/\/login$/)
  await expect(page.getByText('Bienvenido de vuelta')).toBeVisible()
  await expect(page.getByLabel('Correo electrónico')).toBeVisible()
  await expect(page.getByLabel('Contraseña')).toBeVisible()
})

test('protege una ruta privada y conserva el fallback SPA', async ({ page }) => {
  const response = await page.goto('/dashboard')

  expect(response?.ok()).toBe(true)
  await expect(page).toHaveURL(/\/login$/)
  await expect(page.getByText('Bienvenido de vuelta')).toBeVisible()

  await page.goto('/admin')
  await expect(page).toHaveURL(/\/login$/)
})

test('renderiza directamente el catálogo público y envía su búsqueda', async ({ page }) => {
  const requestedQueries: string[] = []
  await page.route('**/api/v1/funding-opportunities?*', async (route) => {
    const requestUrl = new URL(route.request().url())
    requestedQueries.push(requestUrl.searchParams.get('query') ?? '')
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        items: [],
        totalCount: 0,
        pageNumber: 1,
        pageSize: 12,
      }),
    })
  })

  const response = await page.goto('/funding')
  expect(response?.ok()).toBe(true)
  await expect(page.getByRole('heading', { level: 1, name: 'Oportunidades de financiamiento' })).toBeVisible()
  await expect(page.getByText('No encontramos oportunidades')).toBeVisible()

  await page.getByLabel('Buscar oportunidades').fill('agua segura')
  await page.getByRole('button', { name: 'Buscar' }).click()

  await expect.poll(() => requestedQueries).toContain('agua segura')
})

test('valida el formulario sin enviar credenciales', async ({ page }) => {
  await page.goto('/login')
  await page.getByRole('button', { name: 'Ingresar' }).click()

  await expect(page.getByRole('alert', { name: '' }).filter({ hasText: 'Ingresa tu correo' })).toBeVisible()
  await expect(page.getByText('Ingresa tu contraseña')).toBeVisible()
})

test('ofrece acceso usable en la navegación móvil', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')

  await page.getByRole('link', { name: 'Ingresar' }).click()
  await expect(page).toHaveURL(/\/login$/)
  await expect(page.getByLabel('Correo electrónico')).toBeVisible()
})

for (const width of [320, 390, 768, 1024, 1440]) {
  test(`conserva el idioma y permite usar la cabecera a ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 })
    await page.goto('/')
    const selector = page.getByRole('combobox', { name: 'Idioma', exact: true })
    await expect(selector).toBeVisible()
    await selector.selectOption('en')

    await expect(page.getByRole('heading', { level: 1, name: 'Connecting your cause with opportunities.' })).toBeVisible()
    await expect(page.locator('html')).toHaveAttribute('lang', 'en')
    await expect(page.getByRole('combobox', { name: 'Change theme' })).toBeVisible()
    await expect(page.getByRole('link', { name: 'Sign in', exact: true })).toBeInViewport()
    const fits = await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)
    expect(fits).toBe(true)
    await expectNoSeriousAccessibilityViolations(page)

    // Full reload exercises the persisted preference, not just React's in-memory state.
    await page.reload()
    await expect(page.getByRole('combobox', { name: 'Language', exact: true })).toHaveValue('en')
    await expect(page.locator('html')).toHaveAttribute('lang', 'en')
    await page.getByRole('link', { name: 'Sign in', exact: true }).click()
    await expect(page).toHaveURL(/\/login$/)
    await expect(page.getByRole('combobox', { name: 'Language', exact: true })).toHaveValue('en')
    await expect(page.getByRole('main')).not.toHaveAttribute('lang', 'es')
    await expect(page.getByRole('heading', { name: 'Welcome back' })).toBeVisible()

    await page.getByRole('combobox', { name: 'Language', exact: true }).selectOption('es')
    await expect(page.getByRole('combobox', { name: 'Cambiar tema' })).toBeVisible()
    await expect(page.locator('html')).toHaveAttribute('lang', 'es')
  })
}

for (const roles of [['Professional'], ['Admin']]) {
  for (const width of [320, 640, 768, 1024, 1440]) {
    test(`mantiene la cabecera usable con sesión simulada ${roles[0]} a ${width}px`, async ({ page }) => {
      await page.route('**/api/v1/auth/refresh', route => route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          status: 'authenticated',
          accessToken: 'synthetic-ui-test-not-a-credential',
          accessTokenExpiresAtUtc: new Date(Date.now() + 600_000).toISOString(),
          user: {
            publicId: '11111111-1111-1111-1111-111111111111',
            email: 'interface@example.invalid', displayName: 'Organización de prueba',
            preferredLocale: 'es-CL', roles, mfaEnabled: true,
          },
        }),
      }))
      await page.setViewportSize({ width, height: 844 })
      await page.goto('/account')
      await page.getByRole('combobox', { name: 'Idioma', exact: true }).selectOption('en')
      await expect(page.getByRole('combobox', { name: 'Language', exact: true })).toBeInViewport()
      await expect(page.getByRole('button', { name: 'Sign out', exact: true })).toBeInViewport()
      const fits = await page.locator('header').evaluate(header => header.scrollWidth <= header.clientWidth)
      expect(fits).toBe(true)
      // Mi cuenta is bilingual since I18N-04A and now inherits the selected language.
      await expect(page.locator('html')).toHaveAttribute('lang', 'en')
      await expect(page.getByRole('main')).not.toHaveAttribute('lang', 'es')
      await expect(page.getByRole('heading', { name: 'My account', exact: true })).toBeVisible()
      // An admin entry point must remain available on mobile without exposing it to members.
      const mobileAdminLink = page.getByRole('navigation', { name: 'Mobile navigation' }).getByRole('link', { name: 'Administration', exact: true })
      if (roles.includes('Admin') && width < 640) await expect(mobileAdminLink).toBeVisible()
      else await expect(mobileAdminLink).toHaveCount(0)
      if (roles.includes('Admin') && width >= 640) {
        await expect(page.getByRole('link', { name: 'Go to the admin panel', exact: true })).toBeInViewport()
      }
    })
  }
}

test('cumple accesibilidad automatizada básica en inicio, acceso y registro', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  await expectNoSeriousAccessibilityViolations(page)

  await page.goto('/login')
  await expect(page.getByText('Bienvenido de vuelta')).toBeVisible()
  await expectNoSeriousAccessibilityViolations(page)

  await page.goto('/register')
  await expect(page.getByRole('heading', { level: 2, name: 'Crea tu cuenta' })).toBeVisible()
  await expectNoSeriousAccessibilityViolations(page)

  await page.goto('/funding')
  await expect(page.getByRole('heading', { level: 1, name: 'Oportunidades de financiamiento' })).toBeVisible()
  await expectNoSeriousAccessibilityViolations(page)
})

for (const [path, spanishTitle, englishTitle] of [
  ['/login', 'Bienvenido de vuelta', 'Welcome back'],
  ['/register', 'Crea tu cuenta', 'Create your account'],
  ['/forgot-password', 'Recupera tu contraseña', 'Recover your password'],
  ['/reset-password?token=synthetic-token', 'Define una nueva contraseña', 'Set a new password'],
  ['/verify-email?token=synthetic-token', 'Verifica tu correo', 'Verify your email'],
  ['/mfa', 'Verificación en dos pasos', 'Two-step verification'],
  ['/mfa/setup', 'Protege tu cuenta administrativa', 'Protect your admin account'],
  ['/auth/external/callback', 'Acceso con Microsoft', 'Sign in with Microsoft'],
] as const) {
  test(`traduce ${path} y conserva accesibilidad a 320px`, async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 844 })
    await page.goto(path)
    await expect(page.getByRole('heading', { name: spanishTitle, exact: true })).toBeVisible()
    await page.getByRole('combobox', { name: 'Idioma', exact: true }).selectOption('en')
    await expect(page.getByRole('heading', { name: englishTitle, exact: true })).toBeVisible()
    await expect(page.getByRole('main')).not.toHaveAttribute('lang', 'es')
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
    await expectNoSeriousAccessibilityViolations(page)
    await page.getByRole('combobox', { name: 'Change theme', exact: true }).selectOption('dark')
    await expectNoSeriousAccessibilityViolations(page)
  })
}

test('traduce errores visibles sin perder lo escrito ni enviar credenciales', async ({ page }) => {
  await page.goto('/login')
  await page.getByLabel('Correo electrónico').fill('incomplete@')
  await page.getByRole('button', { name: 'Ingresar', exact: true }).click()
  await expect(page.getByText('Ingresa un correo válido')).toBeVisible()
  await page.getByRole('combobox', { name: 'Idioma', exact: true }).selectOption('en')
  await expect(page.getByLabel('Email address')).toHaveValue('incomplete@')
  await expect(page.getByLabel('Email address')).toHaveAccessibleDescription('Enter a valid email')
  await expect(page.getByLabel('Password', { exact: true })).toHaveAccessibleDescription('Enter your password')
  await expectNoSeriousAccessibilityViolations(page)
})

test('muestra el error de acceso traducido con una respuesta sintética', async ({ page }) => {
  await page.route('**/api/v1/auth/login', route => route.fulfill({
    status: 401, contentType: 'application/problem+json',
    body: JSON.stringify({ status: 401, type: 'https://fundingplatform.local/problems/invalid-credentials', title: 'El correo o la contraseña no son válidos.' }),
  }))
  await page.goto('/login')
  await page.getByRole('combobox', { name: 'Idioma', exact: true }).selectOption('en')
  await page.getByLabel('Email address').fill('synthetic@example.invalid')
  await page.getByLabel('Password', { exact: true }).fill('Synthetic-test-only')
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('alert')).toHaveText('The email or password is invalid.')
  await page.getByRole('combobox', { name: 'Language', exact: true }).selectOption('es')
  await expect(page.getByRole('alert')).toHaveText('El correo o la contraseña no son válidos.')
  await expectNoSeriousAccessibilityViolations(page)
  await page.getByRole('combobox', { name: 'Cambiar tema', exact: true }).selectOption('dark')
  await expectNoSeriousAccessibilityViolations(page)
})

test('conserva un QR MFA sintético y su configuración al cambiar de idioma', async ({ page }) => {
  let setupRequests = 0
  await page.route('**/api/v1/auth/login', route => route.fulfill({
    status: 202, contentType: 'application/json',
    body: JSON.stringify({ status: 'mfa_setup_required', mfaSetupToken: 'synthetic-limited-token' }),
  }))
  await page.route('**/api/v1/me/mfa/setup', route => {
    setupRequests += 1
    return route.fulfill({
      status: 200, contentType: 'application/json',
      body: JSON.stringify({ sharedKey: 'JBSWY3DPEHPK3PXP', authenticatorUri: 'otpauth://totp/Synthetic:test@example.invalid?secret=JBSWY3DPEHPK3PXP&issuer=Synthetic' }),
    })
  })
  await page.setViewportSize({ width: 320, height: 844 })
  await page.goto('/login')
  await page.getByLabel('Correo electrónico').fill('synthetic@example.invalid')
  await page.getByLabel('Contraseña', { exact: true }).fill('Synthetic-test-only')
  await page.getByRole('button', { name: 'Ingresar', exact: true }).click()
  await expect(page).toHaveURL(/\/mfa\/setup$/)
  const qr = page.getByRole('img', { name: 'Código QR para configurar MFA' })
  await expect(qr).toBeVisible()
  const paths = await qr.locator('path').evaluateAll(nodes => nodes.map(node => node.getAttribute('d')))
  await page.getByLabel('Código de 6 dígitos').fill('123456')
  await page.getByRole('combobox', { name: 'Idioma', exact: true }).selectOption('en')
  const translatedQr = page.getByRole('img', { name: 'QR code to set up MFA' })
  await expect(translatedQr).toBeVisible()
  expect(await translatedQr.locator('path').evaluateAll(nodes => nodes.map(node => node.getAttribute('d')))).toEqual(paths)
  await expect(page.getByLabel('6-digit code')).toHaveValue('123456')
  expect(setupRequests).toBe(1)
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  await expectNoSeriousAccessibilityViolations(page)
  await page.getByRole('combobox', { name: 'Change theme', exact: true }).selectOption('dark')
  await expectNoSeriousAccessibilityViolations(page)
})

test('expone la revisión aprobada cuando Azure entrega metadatos', async ({ request }) => {
  const expectedReleaseSha = process.env.E2E_EXPECTED_RELEASE_SHA
  test.skip(!expectedReleaseSha, 'Solo aplica a la publicación inmutable de Azure.')

  expect(expectedReleaseSha).toMatch(/^[0-9a-f]{40}$/)
  const response = await request.get('/deploy-meta.json')
  expect(response.ok()).toBe(true)
  const metadata = (await response.json()) as { commitSha?: string }
  expect(metadata.commitSha).toBe(expectedReleaseSha)
})
