import { useEffect, useRef, useState } from 'react'

const WIDTH = 640
const HEIGHT = 360
const REDUCED_MOTION_QUERY = '(prefers-reduced-motion: reduce)'

type SceneNode = { title: string; detail: string; color: string }

const NODES: SceneNode[] = [
  { title: 'Application', detail: 'Declared API facts', color: '#44b78b' },
  { title: 'Route registry', detail: 'Versions + lifecycle', color: '#7fdcb3' },
  { title: 'Manifest v2', detail: 'Deterministic JSON', color: '#f2b84b' },
  { title: 'AI consumers', detail: 'Inspect + validate', color: '#9bb8ff' },
]

function roundedRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  width: number,
  height: number,
  radius: number,
) {
  ctx.beginPath()
  ctx.moveTo(x + radius, y)
  ctx.arcTo(x + width, y, x + width, y + height, radius)
  ctx.arcTo(x + width, y + height, x, y + height, radius)
  ctx.arcTo(x, y + height, x, y, radius)
  ctx.arcTo(x, y, x + width, y, radius)
  ctx.closePath()
}

export function drawManifestScene(
  ctx: CanvasRenderingContext2D,
  width: number,
  height: number,
  phase: number,
) {
  ctx.clearRect(0, 0, width, height)
  ctx.fillStyle = '#08120e'
  ctx.fillRect(0, 0, width, height)

  ctx.strokeStyle = 'rgba(68,183,139,0.09)'
  ctx.lineWidth = 1
  for (let x = 0; x < width; x += 32) {
    ctx.beginPath()
    ctx.moveTo(x, 0)
    ctx.lineTo(x, height)
    ctx.stroke()
  }
  for (let y = 0; y < height; y += 32) {
    ctx.beginPath()
    ctx.moveTo(0, y)
    ctx.lineTo(width, y)
    ctx.stroke()
  }

  const compact = width < 560
  const nodeWidth = compact ? Math.min(width - 44, 360) : Math.min(132, (width - 100) / 4)
  const nodeHeight = compact ? 48 : 86
  const gap = compact ? 22 : (width - nodeWidth * 4) / 5
  const startX = compact ? (width - nodeWidth) / 2 : gap
  const startY = compact ? 28 : (height - nodeHeight) / 2 - 10
  const positions = NODES.map((_, index) => ({
    x: compact ? startX : startX + index * (nodeWidth + gap),
    y: compact ? startY + index * (nodeHeight + gap) : startY,
  }))

  ctx.textAlign = 'center'
  ctx.font = '600 11px ui-monospace, SFMono-Regular, Menlo, monospace'
  ctx.fillStyle = '#8fa89b'
  ctx.fillText('A MACHINE-READABLE CONTRACT PIPELINE', width / 2, compact ? 17 : 38)

  for (let index = 0; index < positions.length - 1; index += 1) {
    const from = positions[index]
    const to = positions[index + 1]
    const x1 = compact ? width / 2 : from.x + nodeWidth
    const y1 = compact ? from.y + nodeHeight : from.y + nodeHeight / 2
    const x2 = compact ? width / 2 : to.x
    const y2 = compact ? to.y : to.y + nodeHeight / 2

    ctx.strokeStyle = 'rgba(127,220,179,0.45)'
    ctx.lineWidth = 2
    ctx.beginPath()
    ctx.moveTo(x1, y1)
    ctx.lineTo(x2, y2)
    ctx.stroke()

    const travel = (phase + index * 0.22) % 1
    const particleX = x1 + (x2 - x1) * travel
    const particleY = y1 + (y2 - y1) * travel
    ctx.beginPath()
    ctx.fillStyle = '#7fdcb3'
    ctx.shadowColor = '#44b78b'
    ctx.shadowBlur = 12
    ctx.arc(particleX, particleY, 4, 0, Math.PI * 2)
    ctx.fill()
    ctx.shadowBlur = 0
  }

  positions.forEach((position, index) => {
    const node = NODES[index]
    roundedRect(ctx, position.x, position.y, nodeWidth, nodeHeight, 12)
    ctx.fillStyle = '#0d1b15'
    ctx.fill()
    ctx.strokeStyle = node.color
    ctx.globalAlpha = 0.72
    ctx.lineWidth = 1.2
    ctx.stroke()
    ctx.globalAlpha = 1

    ctx.beginPath()
    ctx.fillStyle = node.color
    ctx.arc(position.x + 17, position.y + (compact ? 17 : 22), 4, 0, Math.PI * 2)
    ctx.fill()

    ctx.textAlign = compact ? 'left' : 'center'
    ctx.fillStyle = '#ecf3ee'
    ctx.font = '600 12px Inter, ui-sans-serif, sans-serif'
    ctx.fillText(node.title, compact ? position.x + 31 : position.x + nodeWidth / 2, position.y + (compact ? 21 : 47))
    ctx.fillStyle = '#8fa89b'
    ctx.font = '10px Inter, ui-sans-serif, sans-serif'
    ctx.fillText(node.detail, compact ? position.x + 31 : position.x + nodeWidth / 2, position.y + (compact ? 36 : 65))
  })

  ctx.textAlign = 'center'
  ctx.fillStyle = '#8fa89b'
  ctx.font = '10px ui-monospace, SFMono-Regular, Menlo, monospace'
  ctx.fillText('DECLARED FACTS  →  EXPLICIT CONTRACT  →  CONSUMER DECISIONS', width / 2, height - 20)
}

export default function ManifestMotion() {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const [playing, setPlaying] = useState(true)
  const [exporting, setExporting] = useState(false)
  const [message, setMessage] = useState('The animation runs locally in your browser.')

  useEffect(() => {
    const canvas = canvasRef.current
    const context = canvas?.getContext('2d')
    if (!canvas || !context) return

    let frameId = 0
    let phase = 0
    let lastTime = 0
    const reducedMotion = window.matchMedia(REDUCED_MOTION_QUERY).matches

    const resize = () => {
      const bounds = canvas.getBoundingClientRect()
      const ratio = Math.min(window.devicePixelRatio || 1, 2)
      const width = Math.max(280, Math.round(bounds.width * ratio))
      const height = Math.round(320 * ratio)
      if (canvas.width !== width || canvas.height !== height) {
        canvas.width = width
        canvas.height = height
      }
      context.setTransform(ratio, 0, 0, ratio, 0, 0)
      drawManifestScene(context, bounds.width, 320, phase)
    }

    const animate = (time: number) => {
      if (!playing || reducedMotion) return
      if (lastTime) phase = (phase + Math.min(time - lastTime, 50) / 5200) % 1
      lastTime = time
      const bounds = canvas.getBoundingClientRect()
      drawManifestScene(context, bounds.width, 300, phase)
      frameId = window.requestAnimationFrame(animate)
    }

    const observer = new ResizeObserver(resize)
    observer.observe(canvas)
    resize()
    if (playing && !reducedMotion) frameId = window.requestAnimationFrame(animate)

    return () => {
      observer.disconnect()
      window.cancelAnimationFrame(frameId)
    }
  }, [playing])

  async function exportGif() {
    setExporting(true)
    setMessage('Rendering 20 frames and encoding the GIF…')
    try {
      const { encodeGif } = await import('../lib/gif-export')
      const offscreen = document.createElement('canvas')
      offscreen.width = WIDTH
      offscreen.height = HEIGHT
      const context = offscreen.getContext('2d')
      if (!context) throw new Error('Canvas rendering is unavailable in this browser.')

      const frames: ImageData[] = []
      for (let index = 0; index < 20; index += 1) {
        drawManifestScene(context, WIDTH, HEIGHT, index / 20)
        frames.push(context.getImageData(0, 0, WIDTH, HEIGHT))
      }
      const bytes = encodeGif(frames.map((frame) => frame.data), WIDTH, HEIGHT, 120)
      const blob = new Blob([bytes.buffer as ArrayBuffer], { type: 'image/gif' })
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = 'ai-api-contract-manifest-v2.gif'
      document.body.append(link)
      link.click()
      link.remove()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
      setMessage('GIF created and downloaded. No upload or server processing was used.')
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'GIF export failed. Please try again.')
    } finally {
      setExporting(false)
    }
  }

  return (
    <div className="mt-8 overflow-hidden rounded-2xl border border-line bg-ink p-3 sm:p-5">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="font-mono text-xs uppercase tracking-[0.16em] text-leaf">Interactive animation</p>
          <p className="mt-1 text-sm text-mute">Follow the contract from application to consumer.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setPlaying((value) => !value)}
            className="btn btn-ghost px-3 py-2 text-xs"
            aria-pressed={playing}
          >
            {playing ? 'Pause' : 'Play'}
          </button>
          <button
            type="button"
            onClick={exportGif}
            disabled={exporting}
            className="btn btn-primary px-3 py-2 text-xs disabled:cursor-wait disabled:opacity-60"
          >
            {exporting ? 'Creating GIF…' : 'Export GIF'}
          </button>
        </div>
      </div>
      <canvas
        ref={canvasRef}
        className="block h-[320px] w-full rounded-xl"
        role="img"
        aria-label="Animated pipeline: application facts flow through the route registry into a deterministic API Contract Manifest, then to AI consumers."
      />
      <ol className="sr-only">
        <li>Application facts and declarations.</li>
        <li>Registered routes, versions, and lifecycle information.</li>
        <li>Deterministic API Contract Manifest v2 JSON.</li>
        <li>AI consumers inspect and validate the contract.</li>
      </ol>
      <p className="mt-3 min-h-5 text-xs text-mute" aria-live="polite">{message}</p>
      <p className="mt-1 text-[11px] text-mute">GIF encoding is loaded only when you request an export; all rendering stays on this device.</p>
    </div>
  )
}
