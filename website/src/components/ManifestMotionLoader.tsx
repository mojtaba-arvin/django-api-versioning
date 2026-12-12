import { useEffect, useState, type ComponentType } from 'react'

export function ManifestMotionLoader() {
  const [Motion, setMotion] = useState<ComponentType | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let cancelled = false

    import('./ManifestMotion')
      .then((module) => {
        if (!cancelled) setMotion(() => module.default)
      })
      .catch(() => {
        if (!cancelled) setFailed(true)
      })

    return () => {
      cancelled = true
    }
  }, [])

  return (
    <div className="mt-8">
      {Motion ? (
        <Motion />
      ) : (
        <div className="rounded-2xl border border-line bg-ink p-5" aria-label="Animation preview">
          <p className="font-mono text-xs uppercase tracking-[0.16em] text-leaf">Interactive animation</p>
          <p className="mt-2 text-sm text-mute">Application facts → route registry → Manifest v2 → AI consumers</p>
          <p className="mt-3 text-xs text-mute" role="status">
            {failed ? 'The animation could not load. Reload this page to try again.' : 'Loading the interactive preview…'}
          </p>
        </div>
      )}
    </div>
  )
}
