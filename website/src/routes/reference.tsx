import { createFileRoute } from '@tanstack/react-router'
import { ReferencePage } from '../components/ReferencePage'
import { canonicalUrl, site } from '../data/site'

export const Route = createFileRoute('/reference')({
  component: ReferencePage,
  head: () => ({
    meta: [
      { title: `Reference · ${site.name}` },
      {
        name: 'description',
        content:
          'Django API versioning settings, endpoint lifecycle, management commands, and API contract Manifest v2 with advisory migration metadata.',
      },
    ],
    links: canonicalUrl('reference/')
      ? [{ rel: 'canonical', href: canonicalUrl('reference/')! }]
      : [],
  }),
})
