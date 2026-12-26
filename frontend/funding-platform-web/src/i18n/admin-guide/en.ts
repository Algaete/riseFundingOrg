import type { TranslationShape } from '@/i18n/resource-types'
import type { adminGuideEs } from './es'

export const adminGuideEn = {
  title: 'How the platform works',
  intro: 'Nonprofits look for funding and share their projects. Our team reviews listings. Each funder decides whom to support.',
  hint: 'Open a process to see the decisions and shortcuts for the team.',
  expand: 'Show all',
  collapse: 'Hide details',
  paths: 'Platform processes',
  support: 'Daily operations',
  account: {
    title: 'Account and nonprofit',
    first: 'Create account', second: 'Confirm email', third: 'Add nonprofit', last: 'Review profile',
    story: 'The person confirms their email and signs in. On their first visit, they enter the public name, country and type of organization. They can finish the profile later.',
    decision: 'The team marks the nonprofit as verified, rejected or pending and records a private reason. Changes to the profile require a fresh review.',
    note: 'Verification does not change permissions or approve projects. If the email is missing, check the spam folder and request another link after five minutes.',
  },
  project: {
    title: 'Projects',
    first: 'Save draft', second: 'Request review', third: 'Check content', last: 'Publish or revise',
    story: 'The nonprofit saves a private draft and requests publication when ready. The team checks the objective, budget and details that will become public.',
    decision: 'Approval makes the project public. If it needs changes, explain why so the nonprofit can revise and resubmit it.',
    note: 'Publishing a project is free. Applying for funding is a separate step.',
  },
  catalog: {
    title: 'Catalog',
    first: 'Find source', second: 'Draft listing', third: 'Check terms', last: 'Publish listing',
    story: 'The funder or the team drafts a listing. Imports can also create drafts. Check who offers the funding and consult the official source.',
    decision: 'Before publishing, check eligible applicants, project locations, amounts, deadlines and the link. Keep the draft if evidence is missing.',
    note: 'AI can suggest details with citations. A person decides what to save and publish. Published opportunities may already be closed.',
  },
  funding: {
    title: 'Applications',
    first: 'Find funding', second: 'Check eligibility', third: 'Apply externally', last: 'Track outcome',
    story: 'Anyone can browse the catalog. Nonprofits can save favorites and compare their profile and project with the requirements. Matches are estimates.',
    decision: 'The nonprofit checks the current terms and applies through the funder’s official channel. It can track progress, amounts and calendar dates here.',
    note: 'Saving an application here does not submit it. The funder evaluates applications and communicates the outcome.',
  },
  network: {
    title: 'Partnerships',
    first: 'Browse profiles', second: 'Find matches', third: 'Request contact', last: 'Agree on support',
    story: 'Organizations can share projects and impact stories. Stories require permission, as well as consent when sharing personal experiences.',
    decision: 'A nonprofit can find partners or professionals and propose a collaboration. Both parties decide whether to accept and what to contribute.',
    note: 'A match does not send invitations or commit resources. Participating organizations can coordinate through a consortium.',
  },
  plans: {
    title: 'Plans and payments',
    text: 'Registering a nonprofit and publishing projects are free. No card is required. Premium, with full catalog access and advanced filters, is planned for later. Services are quoted separately.'
  },
  inquiries: {
    title: 'Contact and services',
    text: 'Inquiries are private. Check the inbox even if no email arrived. Mark each request as new, in progress or closed.',
  },
  incidents: {
    title: 'Problems and support',
    text: 'If something fails, check which step failed and review the recorded errors. Ask when it happened and what the person was doing. Never ask for passwords or codes.',
  },
  links: {
    users: 'Users', organizations: 'Organizations', review: 'Review projects', projects: 'Public projects',
    sources: 'Sources', imports: 'Imports', funders: 'Funders', funds: 'Funding',
    open: 'Open opportunities for Chile', stories: 'Stories', services: 'Services',
    plans: 'View plans', subscriptions: 'Subscriptions', inbox: 'View inquiries', errors: 'Review errors',
  },
} satisfies TranslationShape<typeof adminGuideEs>
