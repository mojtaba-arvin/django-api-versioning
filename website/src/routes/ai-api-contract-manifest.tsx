import { useState } from 'react'
import { createFileRoute } from '@tanstack/react-router'
import { site, canonicalUrl } from '../data/site'
import { SiteFooter, SiteHeader } from '../components/Layout'
import { ManifestMotionLoader } from '../components/ManifestMotionLoader'

const COMMAND = 'python manage.py export_api_manifest'

const QUESTIONS = [
  'Which endpoints are available in which versions?',
  'Which endpoints have been removed or deprecated?',
  'Which versions or endpoints replace them?',
  'Where should consumers look for migration guidance?',
  'How can CI tools understand this without analyzing the codebase?',
]

const TOP_LEVEL = [
  ['manifest_format_version', 'Format version, separate from API and package versions'],
  ['api_version_range', 'Configured minimum and maximum API versions'],
  ['routes', 'Active and explicitly removed routes, with their state'],
  ['lifecycle', 'Explicit endpoint lifecycle declarations, deprecated_at and sunset'],
  ['removal_boundaries', 'Logical endpoints and the first version they were removed from'],
] as const

const MIGRATION = [
  ['replacement_version', 'Higher than the record’s version and inside the configured range'],
  ['migration_url', 'HTTPS without credentials, or a safe relative docs reference'],
  ['migration_summary', 'Plain text, up to 500 characters'],
] as const

const AUDIENCES = [
  ['API developers and maintainers', 'Clearer visibility into routes, removals, and lifecycle status'],
  ['API consumer teams', 'Ability to discover changes and access migration guidance'],
  ['Integration teams', 'Access to structured information for contract inspection'],
  ['CI and validation tool builders', 'Machine-processable input for change comparison and validation'],
  ['Platform and architecture teams', 'A foundation for building API management and visibility tools'],
]

const FUTURE = [
  'Detecting contract changes between two API versions',
  'Identifying endpoints that require action from API consumers',
  'Automatically validating migration metadata',
  'Generating understandable change reports for consumer teams',
  'Integrating API contracts into release and change-acceptance workflows',
]

export const Route = createFileRoute('/ai-api-contract-manifest')({
  component: AiApiContractManifestPage,
  head: () => ({
    meta: [
      { title: 'AI API Contract Manifest v2 — django-api-versioning' },
      { property: 'og:title', content: 'AI API Contract Manifest v2 — django-api-versioning' },
      { property: 'og:description', content: 'Explore the AI-ready API Contract Manifest v2: a deterministic, machine-readable contract for API routes, version lifecycle, removals, and consumer migration guidance.' },
      {
        name: 'description',
        content:
          'AI API Contract Manifest v2 makes Django API routes, version lifecycle, removals, and consumer migration guidance available as deterministic, machine-readable data.',
      },
    ],
    links: canonicalUrl('ai-api-contract-manifest/') ? [{ rel: 'canonical', href: canonicalUrl('ai-api-contract-manifest/')! }] : [],
  }),
})

function AiApiContractManifestPage() {
  const [copied, setCopied] = useState(false)

  async function copyCommand() {
    try {
      await navigator.clipboard.writeText(COMMAND)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1600)
    } catch {
      setCopied(false)
    }
  }

  return (
    <>
      <SiteHeader />
      <main className="ai-manifest">
      <section className="relative overflow-hidden border-b border-line">
        <div className="grid-bg absolute inset-0 opacity-70 [mask-image:linear-gradient(to_bottom,black,transparent)]" aria-hidden />
        <div className="glow absolute inset-0" aria-hidden />
        <div className="relative mx-auto grid max-w-6xl gap-10 px-5 pb-14 pt-16 md:grid-cols-[1.35fr_1fr] md:items-end md:pb-20 md:pt-24">
          <div className="rise">
            <p className="mb-5 inline-flex items-center gap-2 rounded-full border border-line bg-ink-2/80 px-3 py-1 font-mono text-xs text-mute">
              <span className="h-1.5 w-1.5 rounded-full bg-leaf" aria-hidden />
              Release 1.6.0 · API Contract Manifest v2
            </p>
            <h1 className="font-display text-4xl font-bold leading-[1.04] tracking-tight text-balance sm:text-6xl">
              AI API Contract Manifest <span className="text-leaf">v2.</span>
            </h1>
          </div>
          <div className="rise flex flex-col gap-5 [animation-delay:120ms]">
            <p className="text-lg leading-relaxed text-mute">
              django-api-versioning 1.6.0 turns API versioning and lifecycle information into a
              machine-readable contract that both API developers and API consumers can use to make
              informed decisions.
            </p>
            <button
              type="button"
              onClick={copyCommand}
              className="group flex w-full items-center gap-3 rounded-xl border border-line bg-ink-2/80 px-4 py-3 text-left font-mono text-sm transition hover:border-leaf/70 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-leaf"
              aria-label={`Copy command: ${COMMAND}`}
            >
              <span className="text-leaf">$</span>
              <span className="min-w-0 flex-1 truncate">{COMMAND}</span>
              <span className={copied ? 'text-leaf' : 'text-mute group-hover:text-paper'} aria-hidden>{copied ? '✓' : '⧉'}</span>
            </button>
            <p className="text-xs text-mute" aria-live="polite">{copied ? 'Command copied.' : 'Copy the command to export the manifest.'}</p>
          </div>
        </div>
      </section>

      <section aria-label="Manifest flow illustration" className="border-b border-line bg-ink-2/40 py-12 sm:py-16">
        <div className="mx-auto max-w-6xl px-5">
          <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
            <p className="eyebrow">From application knowledge to a shared contract</p>
            <span className="font-mono text-xs text-mute">MANIFEST V2 · DETERMINISTIC JSON</span>
          </div>
          <div className="manifest-flow relative grid gap-3 md:grid-cols-[1fr_1.15fr_1fr] md:items-center">
            <div className="grid gap-3 sm:grid-cols-2 md:grid-cols-1">
              {[
                ['01', 'Registered routes', 'Versioned endpoint registry'],
                ['02', 'Lifecycle declarations', 'Deprecation and sunset metadata'],
                ['03', 'Removal boundaries', 'Explicitly removed endpoints'],
                ['04', 'Migration guidance', 'Optional maintainer-authored advice'],
              ].map(([n, title, detail]) => (
                <div key={n} className="manifest-node">
                  <span className="manifest-number">{n}</span>
                  <span><strong>{title}</strong><small>{detail}</small></span>
                </div>
              ))}
            </div>
            <div className="manifest-core">
              <span className="font-mono text-xs uppercase tracking-[0.16em] text-leaf">One command</span>
              <code className="my-4 block rounded-lg bg-ink px-3 py-3 text-xs text-paper sm:text-sm">$ python manage.py export_api_manifest</code>
              <div className="flex items-center justify-between border-t border-line pt-4">
                <span className="font-mono text-xs text-mute">api-contract-manifest.json</span>
                <span className="rounded-full bg-leaf/15 px-2.5 py-1 font-mono text-xs text-leaf-2">v2</span>
              </div>
            </div>
            <div className="grid gap-3 sm:grid-cols-2 md:grid-cols-1">
              {[
                ['API teams', 'Inspect routes and lifecycle'],
                ['Consumers', 'Find changes and guidance'],
                ['CI tooling', 'Validate machine-readable data'],
                ['Platform teams', 'Build contract-aware workflows'],
              ].map(([title, detail], i) => (
                <div key={title} className="manifest-node manifest-audience">
                  <span className="manifest-number">{String(i + 1).padStart(2, '0')}</span>
                  <span><strong>{title}</strong><small>{detail}</small></span>
                </div>
              ))}
            </div>
          </div>
          <p className="mt-5 text-center text-xs text-mute">A deterministic projection of declared API information—not a runtime compatibility guarantee.</p>
          <ManifestMotionLoader />
        </div>
      </section>

      <section className="border-b border-line">
        <div className="mx-auto grid max-w-6xl gap-10 px-5 py-16 md:grid-cols-[0.9fr_1.1fr] md:py-20">
          <div className="flex flex-col gap-4">
            <SectionLabel n="01">The problem</SectionLabel>
            <h2 className="section-title">The facts exist. They are just scattered.</h2>
            <p className="max-w-reading leading-relaxed text-mute">
              Traditional documentation is useful for humans, but automated tools can’t always
              extract reliable information from it. Information defined in application code isn’t
              necessarily exposed to consumers as a usable contract.
            </p>
          </div>
          <ol className="flex flex-col">
            {QUESTIONS.map((q, i) => (
              <li key={q} className="flex items-baseline gap-4 border-b border-line py-4 first:pt-0 last:border-b-0">
                <span className="font-mono text-xs text-amber">Q{i + 1}</span>
                <span className="text-lg">{q}</span>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section className="border-b border-line bg-ink-2/40">
        <div className="mx-auto flex max-w-6xl flex-col gap-10 px-5 py-16 md:py-20">
          <div className="flex max-w-2xl flex-col gap-4">
            <SectionLabel n="02">What 1.6.0 delivers</SectionLabel>
            <h2 className="section-title">A deterministic JSON view of the API contract.</h2>
            <p className="leading-relaxed text-mute">
              Manifest v2 records registered routes and their versioning status, exposes endpoint
              lifecycle information, identifies explicit removals, and carries optional,
              author-defined replacement and migration guidance.
            </p>
          </div>
          <div className="grid gap-6 lg:grid-cols-[1.25fr_1fr]">
            <div className="card bg-ink/60 p-5 sm:p-6">
              <h3 className="mb-4 font-mono text-xs tracking-[0.14em] text-mute uppercase">Top-level fields</h3>
              <dl className="flex flex-col">
                {TOP_LEVEL.map(([key, value]) => (
                  <div key={key} className="grid gap-1 border-b border-line py-3 last:border-b-0 sm:grid-cols-[13rem_1fr] sm:gap-4">
                    <dt className="font-mono text-sm text-leaf-2">{key}</dt>
                    <dd className="text-sm text-mute">{value}</dd>
                  </div>
                ))}
              </dl>
            </div>
            <div className="rounded-2xl border border-leaf/40 bg-leaf/[0.06] p-5 sm:p-6 lg:-mt-8">
              <h3 className="mb-4 font-mono text-xs tracking-[0.14em] text-leaf uppercase">Optional migration metadata</h3>
              <dl className="flex flex-col gap-4">
                {MIGRATION.map(([key, value]) => (
                  <div key={key}>
                    <dt className="font-mono text-sm">{key}</dt>
                    <dd className="mt-0.5 text-sm text-mute">{value}</dd>
                  </div>
                ))}
              </dl>
              <p className="mt-5 border-t border-leaf/30 pt-4 text-sm leading-relaxed text-mute">
                These fields are guidance for API consumers. On their own they don’t guarantee
                semantic compatibility or change runtime behavior.
              </p>
            </div>
          </div>
        </div>
      </section>

      <section className="border-b border-line">
        <div className="mx-auto grid max-w-6xl gap-10 px-5 py-16 md:grid-cols-[1fr_1.6fr] md:py-20">
          <div className="flex flex-col gap-4 md:sticky md:top-24 md:self-start">
            <SectionLabel n="03">Who benefits</SectionLabel>
            <h2 className="section-title">One contract, five audiences.</h2>
          </div>
          <ul className="grid gap-px overflow-hidden rounded-2xl border border-line bg-line sm:grid-cols-2">
            {AUDIENCES.map(([who, value], i) => (
              <li key={who} className={`flex flex-col gap-2 bg-ink p-5 ${i === AUDIENCES.length - 1 ? 'sm:col-span-2' : ''}`}>
                <span className="font-display text-lg font-semibold">{who}</span>
                <span className="text-sm leading-relaxed text-mute">{value}</span>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section className="border-b border-line bg-ink-2/40">
        <div className="mx-auto grid max-w-6xl gap-10 px-5 py-16 md:grid-cols-2 md:py-20">
          <div className="flex flex-col gap-5">
            <SectionLabel n="04">Where it leads</SectionLabel>
            <h2 className="section-title">Not another JSON file. A foundation.</h2>
            <p className="max-w-reading leading-relaxed text-mute">
              The goal is to turn implicit knowledge, manual code inspection and scattered docs into
              an official, machine-consumable output. That makes room for:
            </p>
            <ol className="flex flex-col gap-3">
              {FUTURE.map((item, i) => (
                <li key={item} className="flex gap-4">
                  <span className="font-mono text-sm text-mute">{String(i + 1).padStart(2, '0')}</span>
                  <span>{item}</span>
                </li>
              ))}
            </ol>
            <p className="text-sm text-mute">
              These are future possibilities, not features of 1.6.0. The manifest provides the
              infrastructure and data, not the full automation behind them.
            </p>
          </div>
          <aside className="flex flex-col justify-between gap-8 rounded-2xl border border-amber/40 bg-amber/[0.06] p-6 sm:p-8 lg:mt-16">
            <div className="flex flex-col gap-4">
              <p className="font-mono text-xs tracking-[0.16em] text-amber uppercase">Technical value vs. proven value</p>
              <p className="font-display text-2xl leading-snug font-semibold text-balance">
                1.6.0 delivers a new technical capability. Its product value is proven once a real
                consumer project uses the manifest.
              </p>
              <p className="leading-relaxed text-mute">
                For example: detecting a breaking change, an endpoint removal, or a required
                migration from the manifest alone.
              </p>
            </div>
            <a href={site.github} target="_blank" rel="noreferrer" className="btn btn-primary w-fit">
              Explore the project <span aria-hidden>↗</span>
            </a>
          </aside>
        </div>
      </section>
      </main>
      <SiteFooter />
    </>
  )
}

function SectionLabel({ n, children }: { n: string; children: React.ReactNode }) {
  return (
    <p className="eyebrow flex items-center gap-3">
      <span>{n}</span><span className="h-px w-8 bg-line" aria-hidden />{children}
    </p>
  )
}
