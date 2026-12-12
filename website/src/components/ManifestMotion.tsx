import { useCallback, useEffect, useRef, useState } from 'react'
import {
  FORMATS,
  PHASES,
  POSTER_TIME,
  SCENE_DURATION,
  drawScene,
  ensureSceneFonts,
  type SceneFormat,
} from '../lib/manifest-scene'

const FPS = 6
const EXPORT_SCALE = 0.5

export default function ManifestMotion() {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const timeRef = useRef(0)
  const playingRef = useRef(true)
  const formatRef = useRef<SceneFormat>('wide')
  const scaleRef = useRef(1)
  const [format, setFormat] = useState<SceneFormat>('wide')
  const [playing, setPlaying] = useState(true)
  const [time, setTime] = useState(0)
  const [exporting, setExporting] = useState(false)
  const [message, setMessage] = useState('Rendered locally in your browser. No animation assets are loaded by other pages.')

  const sizeCanvas = useCallback(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const logical = FORMATS[formatRef.current]
    const cssWidth = canvas.getBoundingClientRect().width || logical.width
    const ratio = Math.min(2, Math.max(0.5, (cssWidth * (window.devicePixelRatio || 1)) / logical.width))
    scaleRef.current = ratio
    canvas.width = Math.round(logical.width * ratio)
    canvas.height = Math.round(logical.height * ratio)
  }, [])

  useEffect(() => {
    playingRef.current = playing
  }, [playing])

  useEffect(() => {
    formatRef.current = format
    sizeCanvas()
  }, [format, sizeCanvas])

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    let frame = 0
    let last = performance.now()
    let lastUi = 0
    let alive = true
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    if (reduced) {
      timeRef.current = POSTER_TIME
      setTime(POSTER_TIME)
      setPlaying(false)
      playingRef.current = false
    }
    void ensureSceneFonts()
    const render = (now: number) => {
      if (!alive) return
      const delta = Math.min(0.1, (now - last) / 1000)
      last = now
      if (playingRef.current && !reduced) {
        timeRef.current = (timeRef.current + delta) % SCENE_DURATION
      }
      const ctx = canvas.getContext('2d')
      if (ctx) {
        ctx.setTransform(scaleRef.current, 0, 0, scaleRef.current, 0, 0)
        drawScene(ctx, timeRef.current, formatRef.current)
      }
      if (now - lastUi > 80) {
        lastUi = now
        setTime(timeRef.current)
      }
      frame = window.requestAnimationFrame(render)
    }
    sizeCanvas()
    frame = window.requestAnimationFrame(render)
    const observer = new ResizeObserver(sizeCanvas)
    observer.observe(canvas)
    return () => {
      alive = false
      window.cancelAnimationFrame(frame)
      observer.disconnect()
    }
  }, [sizeCanvas])

  const seek = (next: number) => {
    timeRef.current = Math.max(0, Math.min(SCENE_DURATION - 0.001, next))
    setTime(timeRef.current)
  }

  async function exportGif() {
    setExporting(true)
    setMessage('Rendering and encoding the 15-second loop…')
    try {
      const { encodeGif } = await import('../lib/gif-export')
      const logical = FORMATS[format]
      const width = Math.round(logical.width * EXPORT_SCALE)
      const height = Math.round(logical.height * EXPORT_SCALE)
      const offscreen = document.createElement('canvas')
      offscreen.width = width
      offscreen.height = height
      const ctx = offscreen.getContext('2d', { willReadFrequently: true })
      if (!ctx) throw new Error('Canvas rendering is unavailable.')
      await ensureSceneFonts()
      const frames: ImageData[] = []
      const count = Math.round(SCENE_DURATION * FPS)
      for (let index = 0; index < count; index += 1) {
        ctx.setTransform(EXPORT_SCALE, 0, 0, EXPORT_SCALE, 0, 0)
        drawScene(ctx, (POSTER_TIME + index / FPS) % SCENE_DURATION, format)
        frames.push(ctx.getImageData(0, 0, width, height))
        if (index % 6 === 5) await new Promise<void>((resolve) => window.setTimeout(resolve, 0))
      }
      const bytes = encodeGif(frames.map((frame) => frame.data), width, height, 1000 / FPS)
      const blob = new Blob([bytes.buffer as ArrayBuffer], { type: 'image/gif' })
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = `api-contract-manifest-v2-${format === 'wide' ? '16x9' : '1x1'}.gif`
      document.body.append(link)
      link.click()
      link.remove()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
      setMessage('GIF downloaded. Rendering and encoding stayed on this device.')
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'GIF export failed. Please try again.')
    } finally {
      setExporting(false)
    }
  }

  const phase = [...PHASES].reverse().findIndex((item) => time >= item.start)
  const activePhase = phase < 0 ? 0 : PHASES.length - 1 - phase

  return (
    <section className="mt-8 space-y-4" aria-label="Interactive API Contract Manifest animation">
      <div className="overflow-hidden rounded-2xl border border-line bg-[#10281f] p-2 shadow-[0_24px_70px_-35px_rgba(0,0,0,0.65)] sm:p-3">
        <canvas
          ref={canvasRef}
          className="block h-auto w-full rounded-xl"
          style={{ aspectRatio: `${FORMATS[format].width} / ${FORMATS[format].height}` }}
          role="img"
          aria-label="A 15-second animated explanation: scattered API versioning facts are exported through a management command into a Manifest v2 JSON contract, then consumed by maintainers, application teams, integration teams, CI and platform teams."
        />
      </div>
      <div className="rounded-2xl border border-line bg-panel p-3 sm:p-4">
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className="btn btn-primary px-3 py-2 text-xs" onClick={() => setPlaying((value) => !value)} aria-label={playing ? 'Pause animation' : 'Play animation'}>
            {playing ? 'Pause' : 'Play'}
          </button>
          <button type="button" className="btn btn-ghost px-3 py-2 text-xs" onClick={() => { seek(0); setPlaying(true) }}>
            Restart
          </button>
          <span className="min-w-24 font-mono text-xs tabular-nums text-mute">{time.toFixed(1)}s / {SCENE_DURATION}s</span>
          <div className="ml-auto flex gap-1" aria-label="Animation format">
            {(['wide', 'square'] as const).map((value) => (
              <button key={value} type="button" aria-pressed={format === value} onClick={() => setFormat(value)} className={format === value ? 'btn btn-primary px-3 py-2 text-xs' : 'btn btn-ghost px-3 py-2 text-xs'}>
                {FORMATS[value].label}
              </button>
            ))}
          </div>
        </div>
        <div className="mt-4">
          <input className="w-full accent-current" type="range" min="0" max={SCENE_DURATION} step="0.01" value={time} onChange={(event) => seek(Number(event.target.value))} aria-label="Animation timeline" />
          <div className="relative mt-2 h-5">
            {PHASES.map((item, index) => (
              <button key={item.label} type="button" onClick={() => seek(item.start + 0.01)} className={`absolute -translate-x-1/2 font-mono text-[10px] uppercase tracking-wide ${index === activePhase ? 'text-leaf' : 'text-mute'}`} style={{ left: `${(item.start / SCENE_DURATION) * 100}%` }}>
                {item.label}
              </button>
            ))}
          </div>
        </div>
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3">
          <p className="text-xs text-mute" role="status" aria-live="polite">{message}</p>
          <button type="button" className="btn btn-primary px-3 py-2 text-xs disabled:cursor-wait disabled:opacity-60" onClick={exportGif} disabled={exporting}>
            {exporting ? 'Creating GIF…' : 'Export GIF'}
          </button>
        </div>
      </div>
      <p className="text-xs text-mute">The animation and GIF renderer share the same scene definition. GIF encoding is loaded only when requested; reduced-motion preferences show a still frame.</p>
    </section>
  )
}
