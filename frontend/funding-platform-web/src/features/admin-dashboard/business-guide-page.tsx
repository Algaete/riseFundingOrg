import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import {
  ArrowDown, ArrowRight, ArrowUpRight, BookOpen, ChevronDown, ChevronsDownUp,
  ChevronsUpDown, CircleHelp, Files, Handshake, Landmark, LifeBuoy,
  Mail, Search, Users, WalletCards,
} from 'lucide-react'

import { Button } from '@/components/ui/button'
import { cn } from '@/utils/cn'
import type { adminGuideEs } from '@/i18n/admin-guide/es'

const destinations = {
  users: '/admin/users', organizations: '/admin/organizations', review: '/admin/projects',
  projects: '/marketplace', sources: '/admin/sources', imports: '/admin/imports',
  funders: '/admin/funders', funds: '/admin/funding', open: '/funding/explore?countryId=152&onlyOpen=true',
  stories: '/stories', services: '/services', plans: '/pricing', subscriptions: '/admin/subscriptions',
  inbox: '/admin/inquiries', errors: '/admin/errors',
} satisfies Record<keyof typeof adminGuideEs.links, string>

const paths = [
  { key: 'account', icon: Users, color: 'bg-teal-100 text-teal-900 dark:bg-teal-950 dark:text-teal-200', links: ['users', 'organizations'] },
  { key: 'project', icon: Files, color: 'bg-blue-100 text-blue-900 dark:bg-blue-950 dark:text-blue-200', links: ['review', 'projects'] },
  { key: 'catalog', icon: Landmark, color: 'bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-200', links: ['sources', 'imports', 'funders', 'funds'] },
  { key: 'funding', icon: Search, color: 'bg-violet-100 text-violet-900 dark:bg-violet-950 dark:text-violet-200', links: ['open'] },
  { key: 'network', icon: Handshake, color: 'bg-rose-100 text-rose-900 dark:bg-rose-950 dark:text-rose-200', links: ['projects', 'stories'] },
] as const

const operations = [
  { key: 'plans', icon: WalletCards, links: ['plans', 'subscriptions'] },
  { key: 'inquiries', icon: Mail, links: ['inbox', 'services'] },
  { key: 'incidents', icon: LifeBuoy, links: ['errors'] },
] as const

const stages = ['first', 'second', 'third', 'last'] as const
type PathKey = typeof paths[number]['key']

function Shortcuts({ links }: { links: readonly (keyof typeof destinations)[] }) {
  const { t } = useTranslation()
  return <div className="flex flex-wrap gap-x-5 gap-y-2">
    {links.map(link => <Link key={link} to={destinations[link]}
      className="inline-flex items-center gap-1 rounded-sm py-1 text-sm font-semibold text-primary underline-offset-4 hover:underline focus-visible:outline-2">
      {t(`adminGuide.links.${link}`)}<ArrowUpRight aria-hidden="true" className="size-4 shrink-0" />
    </Link>)}
  </div>
}

function ProcessRow({ path, open, onToggle }: {
  path: typeof paths[number]
  open: boolean
  onToggle: () => void
}) {
  const { t } = useTranslation()
  const { key, color, icon: Icon } = path
  const title = t(`adminGuide.${key}.title`)
  const panelId = `guide-${key}`
  return <section aria-labelledby={`${panelId}-title`} className="min-w-0">
    <h3>
      <button type="button" aria-expanded={open} aria-controls={panelId} onClick={onToggle}
        className={cn('grid w-full cursor-pointer grid-cols-[1fr_auto] items-center gap-3 px-4 py-4 text-left hover:bg-muted/60 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring lg:grid-cols-[11rem_1fr_auto] lg:px-5 lg:py-5', open && 'bg-muted/40')}>
        <span id={`${panelId}-title`} className="flex items-center gap-3 font-semibold">
          <span className={cn('rounded-xl p-2.5', color)}><Icon className="size-5" aria-hidden="true" /></span>
          {title}
        </span>
        <span className="col-span-2 row-start-2 grid gap-1 sm:grid-cols-4 sm:gap-0 lg:col-span-1 lg:col-start-2 lg:row-start-1">
          {stages.map((stage, index) => (
            <span key={stage} className="flex items-center gap-2 text-sm leading-snug font-medium sm:gap-1">
              {index > 0 && <ArrowRight className="hidden size-4 shrink-0 text-muted-foreground sm:block" aria-hidden="true" />}
              <span className="flex w-10 shrink-0 justify-center sm:hidden" aria-hidden="true">
                {index === 0 ? <span className="size-2 rounded-full bg-primary" /> : <ArrowDown className="size-4 text-muted-foreground" />}
              </span>
              <span className={cn('min-w-0 flex-1 rounded-lg px-2 py-1.5 sm:text-center', stage === 'last' && color)}>
                {t(`adminGuide.${key}.${stage}`)}
              </span>
            </span>
          ))}
        </span>
        <ChevronDown className={cn('col-start-2 row-start-1 size-5 text-muted-foreground lg:col-start-3', open && 'rotate-180')} aria-hidden="true" />
      </button>
    </h3>
    <div id={panelId} hidden={!open} className="space-y-4 px-5 pt-2 pb-5 text-sm leading-6 lg:pl-[4.5rem]">
      <div className="grid gap-3 lg:grid-cols-2 lg:gap-8">
        <p>{t(`adminGuide.${key}.story`)}</p>
        <p>{t(`adminGuide.${key}.decision`)}</p>
      </div>
      <p className="flex items-start gap-2 rounded-lg bg-muted px-3 py-2.5">
        <CircleHelp className="mt-1 size-4 shrink-0 text-primary" aria-hidden="true" />
        {t(`adminGuide.${key}.note`)}
      </p>
      <Shortcuts links={path.links} />
    </div>
  </section>
}

export default function BusinessGuidePage() {
  const { t } = useTranslation()
  const [open, setOpen] = useState<PathKey[]>([])
  const allOpen = open.length === paths.length
  const ToggleIcon = allOpen ? ChevronsDownUp : ChevronsUpDown

  return <div className="space-y-7">
    <header className="space-y-2">
      <p className="flex items-center gap-2 text-sm font-bold text-primary">
        <BookOpen className="size-4" aria-hidden="true" />{t('navigation.businessGuide')}
      </p>
      <h1 className="text-3xl font-bold tracking-tight">{t('adminGuide.title')}</h1>
      <p className="max-w-3xl leading-7 text-muted-foreground">{t('adminGuide.intro')}</p>
    </header>
    <section aria-labelledby="guide-paths" className="space-y-3">
      <h2 id="guide-paths" className="sr-only">{t('adminGuide.paths')}</h2>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-muted-foreground">{t('adminGuide.hint')}</p>
        <Button type="button" variant="outline" size="sm" onClick={() => setOpen(allOpen ? [] : paths.map(path => path.key))}>
          <ToggleIcon aria-hidden="true" />{t(allOpen ? 'adminGuide.collapse' : 'adminGuide.expand')}
        </Button>
      </div>
      <div className="divide-y overflow-hidden rounded-2xl border bg-card text-card-foreground shadow-sm">
        {paths.map(path => <ProcessRow key={path.key} path={path} open={open.includes(path.key)}
          onToggle={() => setOpen(current => current.includes(path.key)
            ? current.filter(key => key !== path.key) : [...current, path.key])} />)}
      </div>
    </section>
    <section aria-labelledby="guide-support" className="space-y-3">
      <h2 id="guide-support" className="text-xl font-bold">{t('adminGuide.support')}</h2>
      <div className="grid gap-4 lg:grid-cols-3">
        {operations.map(({ key, icon: Icon, links }) => (
          <section key={key} className="flex flex-col gap-3 rounded-xl border bg-card p-5 text-card-foreground">
            <h3 className="flex items-center gap-2 font-semibold">
              <Icon className="size-5 shrink-0 text-primary" aria-hidden="true" />{t(`adminGuide.${key}.title`)}
            </h3>
            <p className="flex-1 text-sm leading-6 text-muted-foreground">{t(`adminGuide.${key}.text`)}</p>
            <Shortcuts links={links} />
          </section>
        ))}
      </div>
    </section>
  </div>
}
