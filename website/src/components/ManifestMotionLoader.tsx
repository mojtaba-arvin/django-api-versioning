import { useEffect, useRef, useState, type ComponentType } from 'react'

export function ManifestMotionLoader() {
  const hostRef = useRef<HTMLDivElement>(null)
  const [Motion, setMotion] = useState<ComponentType | null>(null)

  useEffect(() => {
    const host = hostRef.current
    if (!host) return

    let cancelled = false
    const load = async () => {
      const module = await import('./ManifestMotion')
      if (!cancelled) setMotion(() => module.default)
    }

    if (!('IntersectionObserver' in window)) {
      void load()
      return () => { cancelled = true }
    }

    const observer = new IntersectionObserver((entries) => {
      if (entries.some((entry) => entry.isIntersecting)) {
        observer.disconnect()
        void load()
      }
    }, { rootMargin: '240px 0px' })

    observer.observe(host)
    return () => {
      cancelled = true
      observer.disconnect()
    }
  }, [])

  return (
    <div ref={hostRef} className="mt-8">
      {Motion ? (
        <Motion />
      ) : (
        <div className="rounded-2xl border border-line bg-ink p-5" aria-label="Animation preview">
          <p className="font-mono text-xs uppercase tracking-[0.16em] text-leaf">Interactive animation</p>
          <p className="mt-2 text-sm text-mute">Application facts → route registry → Manifest v2 → AI consumers</p>
          <p className="mt-3 text-xs text-mute">The interactive preview loads when this section approaches the viewport.</p>
        </div>
      )}
    </div>
  )
}
