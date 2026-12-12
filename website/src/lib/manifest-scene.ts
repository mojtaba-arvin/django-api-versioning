/**
 * The animated "Manifest v2" diagram.
 *
 * Everything is drawn with the Canvas 2D API from a single pure function,
 * `drawScene(ctx, t, format)`, so the on-page player and the GIF exporter
 * render exactly the same frames. Coordinates are logical pixels of the
 * chosen format (1280×720 or 1080×1080); callers scale the context.
 */

export type SceneFormat = 'wide' | 'square'

export const SCENE_DURATION = 15 // seconds, loops seamlessly
/** The frame used as the GIF's first frame (and the reduced-motion still). */
export const POSTER_TIME = 12.4

export const FORMATS: Record<
  SceneFormat,
  { width: number; height: number; label: string; hint: string }
> = {
  wide: { width: 1280, height: 720, label: '16:9', hint: 'X, LinkedIn, slides' },
  square: { width: 1080, height: 1080, label: '1:1', hint: 'LinkedIn & Instagram feed' },
}

export const PHASES = [
  { start: 0, label: 'Scattered' },
  { start: 3, label: 'Export' },
  { start: 5, label: 'Manifest' },
  { start: 8.5, label: 'Consume' },
  { start: 11.5, label: 'Contract' },
] as const

export function phaseIndexAt(t: number): number {
  let idx = 0
  PHASES.forEach((p, i) => {
    if (t >= p.start) idx = i
  })
  return idx
}

/* ------------------------------------------------------------------ */
/* Palette & type                                                      */
/* ------------------------------------------------------------------ */

const C = {
  bg: '#07110c',
  bgDeep: '#020604',
  panel: '#0d2117',
  panel2: '#173a28',
  border: '#6b9679',
  ink: '#f8fcf9',
  muted: '#d6e7dc',
  dim: '#d5e8dc',
  mint: '#91ffc1',
  mintDeep: '#65d99b',
  amber: '#ffdb78',
  coral: '#ffad9d',
  key: '#effff5',
  str: '#ffe8ad',
}

const DISPLAY = '"Bricolage Grotesque", "Figtree", sans-serif'
const BODY = '"Figtree", sans-serif'
const MONO = '"JetBrains Mono", ui-monospace, monospace'

export async function ensureSceneFonts(): Promise<void> {
  if (typeof document === 'undefined' || !document.fonts) return
  const specs = [
    `800 36px ${DISPLAY}`,
    `700 26px ${DISPLAY}`,
    `600 16px ${BODY}`,
    `400 13px ${BODY}`,
    `500 italic 17px ${BODY}`,
    `400 14px ${MONO}`,
    `700 13px ${MONO}`,
  ]
  try {
    await Promise.all(specs.map((s) => document.fonts.load(s)))
  } catch {
    // Fall back to system fonts; the scene still renders.
  }
}

/* ------------------------------------------------------------------ */
/* Content                                                             */
/* ------------------------------------------------------------------ */

const SOURCES = [
  { icon: '</>', label: 'Source code', sub: 'urls.py, decorators' },
  { icon: 'md', label: 'Docs site', sub: 'written for humans' },
  { icon: 'wiki', label: 'Wiki pages', sub: 'maybe out of date' },
  { icon: '±', label: 'Changelog', sub: 'free-form notes' },
  { icon: '??', label: 'Team memory', sub: 'implicit knowledge' },
]

const AUDIENCES = [
  { icon: 'dev', label: 'API maintainers', sub: 'routes & lifecycle' },
  { icon: 'app', label: 'Consumer teams', sub: 'migration guidance' },
  { icon: 'int', label: 'Integration teams', sub: 'contract inspection' },
  { icon: 'ci', label: 'CI & validation', sub: 'diff & validation input' },
  { icon: 'plt', label: 'Platform teams', sub: 'API tooling base' },
]

const QUESTIONS = [
  'Which endpoints exist in v2?',
  'Was /orders/ deprecated?',
  'What replaces it?',
  'Where is the migration guide?',
  'How would CI even know?',
]

const COMMAND = 'python manage.py export_api_manifest'

type LineTag = 'active' | 'deprecated' | 'removed' | 'migration' | null

/** Excerpt of a Manifest v2 document (field names follow the v2 schema). */
const MANIFEST: { text: string; tag: LineTag; note?: string }[] = [
  { text: '{', tag: null },
  { text: '  "manifest_format_version": 2,', tag: null },
  { text: '  "api_version_range": { "minimum": 1, "maximum": 3 },', tag: null },
  { text: '  "routes": [', tag: null },
  { text: '    { "route": "api/v1/orders/", "version": 1, "state": "active" },', tag: 'active' },
  { text: '    { "route": "api/v2/orders/", "version": 2, "state": "active" },', tag: 'active' },
  { text: '    { "route": "api/v3/invoices/", "version": 3, "state": "removed" }', tag: 'removed', note: 'removed' },
  { text: '  ],', tag: null },
  { text: '  "lifecycle": [{ "logical_endpoint": "orders", "version": 1,', tag: 'deprecated', note: 'deprecated' },
  { text: '    "method": "GET", "deprecated_at": "2026-01-01T00:00:00Z",', tag: 'deprecated' },
  { text: '    "sunset": "2027-06-01T00:00:00Z",', tag: 'deprecated' },
  { text: '    "replacement_version": 2,', tag: 'migration' },
  { text: '    "migration_url": "guides/orders-v2.md",', tag: 'migration', note: 'migration guidance' },
  { text: '    "migration_summary": "Use the v2 order representation." }],', tag: 'migration' },
  { text: '  "removal_boundaries": [', tag: 'removed' },
  { text: '    { "logical_endpoint": "invoices", "from_version": 3 }', tag: 'removed', note: 'explicit removal' },
  { text: '  ]', tag: null },
  { text: '}', tag: null },
]

const TAG_COLOR: Record<Exclude<LineTag, null>, string> = {
  active: C.mint,
  deprecated: C.amber,
  removed: C.coral,
  migration: C.mint,
}

type Token = { text: string; col: number; color: string }

function tokenize(line: string): Token[] {
  const out: Token[] = []
  const re = /("(?:[^"\\]|\\.)*")(\s*:)?|(-?\d+(?:\.\d+)?)|(null|true|false)|([{}[\],:])/g
  let m: RegExpExecArray | null
  while ((m = re.exec(line))) {
    if (m[1]) {
      const isKey = Boolean(m[2])
      out.push({ text: m[1], col: m.index, color: isKey ? C.key : C.str })
      if (m[2]) out.push({ text: m[2], col: m.index + m[1].length, color: C.dim })
    } else if (m[3]) out.push({ text: m[3], col: m.index, color: C.amber })
    else if (m[4]) out.push({ text: m[4], col: m.index, color: C.dim })
    else if (m[5]) out.push({ text: m[5], col: m.index, color: C.dim })
  }
  return out
}

const MANIFEST_TOKENS = MANIFEST.map((l) => tokenize(l.text))

const CAPTIONS: { start: number; end: number; text: string; sub?: string }[] = [
  { start: 0, end: 3, text: 'Versioning facts live in code, docs, wikis and people’s heads.' },
  { start: 3, end: 5, text: 'One management command exports the contract.' },
  { start: 5, end: 8.5, text: 'Manifest v2: deterministic JSON for routes, lifecycle and removals.' },
  { start: 8.5, end: 11.5, text: 'Consumers and CI read one contract instead of guessing.' },
  {
    start: 11.5,
    end: 15,
    text: 'API versioning and lifecycle, as a machine-readable contract.',
    sub: 'v1.6.0 ships the infrastructure and data. Diffing, validation and change reports build on it.',
  },
]

/* ------------------------------------------------------------------ */
/* Layout                                                              */
/* ------------------------------------------------------------------ */

type Rect = { x: number; y: number; w: number; h: number }
type Pt = { x: number; y: number }

interface Layout {
  W: number
  H: number
  pad: number
  vertical: boolean
  sources: Rect[]
  audiences: Rect[]
  terminal: Rect
  manifest: Rect
  caption: { x: number; y: number; w: number }
  footerY: number
  /** Connector endpoints */
  inbound: [Pt, Pt][]
  outbound: [Pt, Pt][]
}

const layouts: Partial<Record<SceneFormat, Layout>> = {}

function getLayout(format: SceneFormat): Layout {
  const cached = layouts[format]
  if (cached) return cached
  let l: Layout
  if (format === 'wide') {
    const W = 1280
    const H = 720
    const col = (x: number) =>
      Array.from({ length: 5 }, (_, i) => ({ x, y: 150 + i * 94, w: 200, h: 76 }))
    const sources = col(48)
    const audiences = col(1032)
    const terminal = { x: 300, y: 150, w: 680, h: 76 }
    const manifest = { x: 300, y: 242, w: 680, h: 380 }
    l = {
      W,
      H,
      pad: 48,
      vertical: false,
      sources,
      audiences,
      terminal,
      manifest,
      caption: { x: 48, y: 652, w: 1184 },
      footerY: 704,
      inbound: sources.map((s) => [
        { x: s.x + s.w, y: s.y + s.h / 2 },
        { x: terminal.x, y: terminal.y + terminal.h / 2 },
      ]),
      outbound: audiences.map((a, i) => [
        { x: manifest.x + manifest.w, y: manifest.y + 40 + i * ((manifest.h - 80) / 4) },
        { x: a.x, y: a.y + a.h / 2 },
      ]),
    }
  } else {
    const W = 1080
    const H = 1080
    const row = (y: number, h: number) =>
      Array.from({ length: 5 }, (_, i) => ({ x: 52 + i * 198, y, w: 184, h }))
    const sources = row(150, 76)
    const audiences = row(782, 84)
    const terminal = { x: 52, y: 266, w: 976, h: 76 }
    const manifest = { x: 52, y: 358, w: 976, h: 380 }
    l = {
      W,
      H,
      pad: 52,
      vertical: true,
      sources,
      audiences,
      terminal,
      manifest,
      caption: { x: 52, y: 934, w: 976 },
      footerY: 1036,
      inbound: sources.map((s, i) => [
        { x: s.x + s.w / 2, y: s.y + s.h },
        { x: terminal.x + terminal.w * (0.18 + i * 0.16), y: terminal.y },
      ]),
      outbound: audiences.map((a, i) => [
        { x: manifest.x + manifest.w * (0.1 + i * 0.2), y: manifest.y + manifest.h },
        { x: a.x + a.w / 2, y: a.y },
      ]),
    }
  }
  layouts[format] = l
  return l
}

/* ------------------------------------------------------------------ */
/* Helpers                                                             */
/* ------------------------------------------------------------------ */

const clamp = (v: number, a = 0, b = 1) => Math.min(b, Math.max(a, v))
const prog = (t: number, a: number, b: number) => clamp((t - a) / (b - a))
const easeOut = (x: number) => 1 - Math.pow(1 - x, 3)
const easeInOut = (x: number) => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2)

let master = 1
function alpha(ctx: CanvasRenderingContext2D, a: number) {
  ctx.globalAlpha = clamp(a) * master
}

function rr(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  const rad = Math.min(r, w / 2, h / 2)
  ctx.beginPath()
  ctx.moveTo(x + rad, y)
  ctx.arcTo(x + w, y, x + w, y + h, rad)
  ctx.arcTo(x + w, y + h, x, y + h, rad)
  ctx.arcTo(x, y + h, x, y, rad)
  ctx.arcTo(x, y, x + w, y, rad)
  ctx.closePath()
}

function bezier(p0: Pt, p3: Pt, vertical: boolean) {
  if (vertical) {
    const my = (p0.y + p3.y) / 2
    return [p0, { x: p0.x, y: my }, { x: p3.x, y: my }, p3] as const
  }
  const mx = (p0.x + p3.x) / 2
  return [p0, { x: mx, y: p0.y }, { x: mx, y: p3.y }, p3] as const
}

function bezierAt(b: readonly [Pt, Pt, Pt, Pt], u: number): Pt {
  const v = 1 - u
  const a = v * v * v
  const c1 = 3 * v * v * u
  const c2 = 3 * v * u * u
  const d = u * u * u
  return {
    x: a * b[0].x + c1 * b[1].x + c2 * b[2].x + d * b[3].x,
    y: a * b[0].y + c1 * b[1].y + c2 * b[2].y + d * b[3].y,
  }
}

function strokeBezier(ctx: CanvasRenderingContext2D, b: readonly [Pt, Pt, Pt, Pt]) {
  ctx.beginPath()
  ctx.moveTo(b[0].x, b[0].y)
  ctx.bezierCurveTo(b[1].x, b[1].y, b[2].x, b[2].y, b[3].x, b[3].y)
  ctx.stroke()
}

function wrap(ctx: CanvasRenderingContext2D, text: string, maxW: number): string[] {
  const words = text.split(' ')
  const lines: string[] = []
  let cur = ''
  for (const w of words) {
    const next = cur ? `${cur} ${w}` : w
    if (ctx.measureText(next).width > maxW && cur) {
      lines.push(cur)
      cur = w
    } else cur = next
  }
  if (cur) lines.push(cur)
  return lines
}

function fitFont(
  ctx: CanvasRenderingContext2D,
  text: string,
  maxW: number,
  size: number,
  min: number,
  spec: (px: number) => string,
) {
  let px = size
  ctx.font = spec(px)
  while (px > min && ctx.measureText(text).width > maxW) {
    px -= 0.5
    ctx.font = spec(px)
  }
}

function check(ctx: CanvasRenderingContext2D, cx: number, cy: number, r: number, color: string) {
  ctx.fillStyle = color
  ctx.beginPath()
  ctx.arc(cx, cy, r, 0, Math.PI * 2)
  ctx.fill()
  ctx.strokeStyle = C.bgDeep
  ctx.lineWidth = 2
  ctx.lineCap = 'round'
  ctx.lineJoin = 'round'
  ctx.beginPath()
  ctx.moveTo(cx - r * 0.45, cy + r * 0.02)
  ctx.lineTo(cx - r * 0.1, cy + r * 0.36)
  ctx.lineTo(cx + r * 0.48, cy - r * 0.34)
  ctx.stroke()
}

/* ------------------------------------------------------------------ */
/* Static background (cached per format)                               */
/* ------------------------------------------------------------------ */

const bgCache: Partial<Record<SceneFormat, HTMLCanvasElement>> = {}

function getBackground(format: SceneFormat): HTMLCanvasElement {
  const hit = bgCache[format]
  if (hit) return hit
  const { W, H } = getLayout(format)
  const c = document.createElement('canvas')
  // Render at 2× so it stays crisp on retina previews and HD exports.
  c.width = W * 2
  c.height = H * 2
  const g = c.getContext('2d')!
  g.scale(2, 2)
  g.fillStyle = C.bg
  g.fillRect(0, 0, W, H)
  g.fillStyle = 'rgba(239,232,216,0.07)'
  for (let y = 12; y < H; y += 24) {
    for (let x = 12; x < W; x += 24) {
      g.fillRect(x - 0.75, y - 0.75, 1.5, 1.5)
    }
  }
  bgCache[format] = c
  return c
}

/* ------------------------------------------------------------------ */
/* Pieces                                                              */
/* ------------------------------------------------------------------ */

function drawHeader(ctx: CanvasRenderingContext2D, l: Layout, t: number) {
  const x = l.pad
  ctx.globalAlpha = 1
  // Tag pill
  ctx.font = `700 13px ${MONO}`
  const tag = 'django-api-versioning'
  const ver = 'v1.6.0'
  const tw = ctx.measureText(tag).width
  const vw = ctx.measureText(ver).width
  rr(ctx, x, 34, tw + vw + 40, 28, 14)
  ctx.fillStyle = C.panel
  ctx.fill()
  ctx.strokeStyle = C.border
  ctx.lineWidth = 1
  ctx.stroke()
  ctx.textBaseline = 'middle'
  ctx.fillStyle = C.muted
  ctx.fillText(tag, x + 14, 48.5)
  ctx.fillStyle = C.mint
  ctx.fillText(ver, x + 26 + tw, 48.5)

  ctx.font = `800 38px ${DISPLAY}`
  ctx.fillStyle = C.ink
  ctx.textBaseline = 'alphabetic'
  ctx.fillText('API Contract Manifest v2', x, 112)

  // Phase steps (right aligned)
  const steps = PHASES.slice(0, 4)
  ctx.font = `500 13px ${MONO}`
  const gap = 22
  const widths = steps.map((s, i) => ctx.measureText(`0${i + 1} ${s.label}`).width)
  let sx = l.W - l.pad - widths.reduce((a, b) => a + b, 0) - gap * (steps.length - 1)
  const current = phaseIndexAt(t)
  steps.forEach((s, i) => {
    const label = `0${i + 1} ${s.label}`
    const done = current > i
    const active = current === i
    ctx.textBaseline = 'middle'
    ctx.fillStyle = active ? C.ink : done ? C.muted : C.dim
    ctx.fillText(label, sx, 48.5)
    if (active || done) {
      ctx.fillStyle = active ? C.mint : C.mintDeep
      ctx.fillRect(sx, 62, widths[i], 2)
    }
    sx += widths[i] + gap
  })
  ctx.textBaseline = 'alphabetic'
}

function drawFooter(ctx: CanvasRenderingContext2D, l: Layout) {
  ctx.globalAlpha = 1
  ctx.font = `400 12px ${MONO}`
  ctx.fillStyle = C.dim
  ctx.textBaseline = 'alphabetic'
  ctx.fillText('github.com/mojtaba-arvin/django-api-versioning', l.pad, l.footerY)
  const right = 'python manage.py export_api_manifest'
  ctx.fillText(right, l.W - l.pad - ctx.measureText(right).width, l.footerY)
}

function drawNodeCard(
  ctx: CanvasRenderingContext2D,
  r: Rect,
  item: { icon: string; label: string; sub: string },
  opts: { a: number; lit: number; ghost: boolean; accent: string; dx?: number; dy?: number; rot?: number },
) {
  if (opts.a <= 0.001) return
  ctx.save()
  const cx = r.x + r.w / 2 + (opts.dx ?? 0)
  const cy = r.y + r.h / 2 + (opts.dy ?? 0)
  ctx.translate(cx, cy)
  if (opts.rot) ctx.rotate(opts.rot)
  const x = -r.w / 2
  const y = -r.h / 2
  alpha(ctx, opts.a)
  rr(ctx, x, y, r.w, r.h, 12)
  ctx.fillStyle = opts.ghost ? C.bg : opts.lit > 0 ? C.panel2 : C.panel
  ctx.fill()
  ctx.lineWidth = opts.lit > 0 ? 1.5 : 1
  ctx.strokeStyle = opts.lit > 0.5 ? opts.accent : C.border
  if (opts.ghost) ctx.setLineDash([4, 4])
  ctx.stroke()
  ctx.setLineDash([])

  // Icon token
  const isz = 34
  const ix = x + 12
  const iy = -isz / 2
  rr(ctx, ix, iy, isz, isz, 8)
  ctx.fillStyle = opts.lit > 0.5 ? opts.accent : C.bgDeep
  ctx.fill()
  ctx.font = `700 12px ${MONO}`
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  ctx.fillStyle = opts.lit > 0.5 ? C.bgDeep : C.muted
  ctx.fillText(item.icon, ix + isz / 2, 0.5)
  ctx.textAlign = 'left'

  const tx = ix + isz + 10
  const avail = x + r.w - tx - 8
  fitFont(ctx, item.label, avail, 15, 11, (px) => `600 ${px}px ${BODY}`)
  ctx.fillStyle = C.ink
  ctx.textBaseline = 'alphabetic'
  ctx.fillText(item.label, tx, -2)
  fitFont(ctx, item.sub, avail, 12, 10, (px) => `400 ${px}px ${BODY}`)
  ctx.fillStyle = C.muted
  ctx.fillText(item.sub, tx, 15)

  if (opts.lit > 0) {
    alpha(ctx, opts.a * opts.lit)
    const s = 0.6 + 0.4 * easeOut(opts.lit)
    check(ctx, x + r.w - 2, y + 2, 9 * s, opts.accent)
  }
  ctx.restore()
}

/* ------------------------------------------------------------------ */
/* Main draw                                                           */
/* ------------------------------------------------------------------ */

export function drawScene(ctx: CanvasRenderingContext2D, rawT: number, format: SceneFormat) {
  const l = getLayout(format)
  const t = ((rawT % SCENE_DURATION) + SCENE_DURATION) % SCENE_DURATION
  ctx.save()
  ctx.globalAlpha = 1
  ctx.drawImage(getBackground(format), 0, 0, l.W, l.H)
  drawHeader(ctx, l, t)
  drawFooter(ctx, l)

  // Everything below fades out at the end so the loop restarts cleanly.
  master = 1 - easeInOut(prog(t, 14.25, 14.95))

  /* ---- Connectors (behind cards) ---- */
  const flowIn = prog(t, 4.9, 5.3)
  const flowOut = prog(t, 8.9, 9.3)
  ctx.lineWidth = 1.5
  l.inbound.forEach(([a, b]) => {
    if (flowIn <= 0) return
    const bz = bezier(a, b, l.vertical)
    alpha(ctx, 0.55 * flowIn)
    ctx.strokeStyle = C.border
    strokeBezier(ctx, bz)
  })
  l.outbound.forEach(([a, b], i) => {
    if (flowOut <= 0) return
    const bz = bezier(a, b, l.vertical)
    alpha(ctx, 0.55 * flowOut)
    ctx.strokeStyle = t > 9.4 + i * 0.28 + 0.7 ? C.mintDeep : C.border
    strokeBezier(ctx, bz)
  })

  /* ---- Particles: sources → terminal ---- */
  l.inbound.forEach(([a, b], i) => {
    const bz = bezier(a, b, l.vertical)
    for (let k = 0; k < 3; k++) {
      const start = 5.0 + i * 0.16 + k * 0.34
      const u = prog(t, start, start + 0.7)
      if (u <= 0 || u >= 1) continue
      const p = bezierAt(bz, easeInOut(u))
      alpha(ctx, Math.sin(u * Math.PI))
      ctx.fillStyle = k === 1 ? C.str : C.mint
      ctx.beginPath()
      ctx.arc(p.x, p.y, 3.5, 0, Math.PI * 2)
      ctx.fill()
    }
  })

  /* ---- Particles: manifest → audiences ---- */
  l.outbound.forEach(([a, b], i) => {
    const bz = bezier(a, b, l.vertical)
    for (let k = 0; k < 2; k++) {
      const start = 9.4 + i * 0.28 + k * 0.3
      const u = prog(t, start, start + 0.7)
      if (u <= 0 || u >= 1) continue
      const p = bezierAt(bz, easeInOut(u))
      alpha(ctx, Math.sin(u * Math.PI))
      ctx.fillStyle = C.mint
      rr(ctx, p.x - 5, p.y - 4, 10, 8, 2)
      ctx.fill()
    }
  })

  /* ---- Sources (scattered → aligned) ---- */
  const settle = easeInOut(prog(t, 2.9, 3.9))
  const consumed = prog(t, 5.4, 7.2)
  l.sources.forEach((r, i) => {
    const appear = easeOut(prog(t, 0.15 + i * 0.16, 0.75 + i * 0.16))
    const scatter = 1 - settle
    const seed = [
      [14, -6, -0.05],
      [-10, 8, 0.04],
      [18, 4, -0.03],
      [-6, -10, 0.06],
      [12, 10, -0.045],
    ][i]
    const jx = Math.sin(t * 2.1 + i * 1.7) * 3
    const jy = Math.cos(t * 1.7 + i) * 3
    drawNodeCard(ctx, r, SOURCES[i], {
      a: appear * (1 - 0.35 * consumed),
      lit: 0,
      ghost: false,
      accent: C.mint,
      dx: scatter * (seed[0] + jx),
      dy: scatter * (seed[1] + jy) + (1 - appear) * 12,
      rot: scatter * seed[2],
    })
  })

  /* ---- Audiences (ghosted → lit) ---- */
  l.audiences.forEach((r, i) => {
    const appear = easeOut(prog(t, 0.9 + i * 0.1, 1.5 + i * 0.1))
    const arrive = 9.4 + i * 0.28 + 0.7
    const lit = easeOut(prog(t, arrive, arrive + 0.35))
    drawNodeCard(ctx, r, AUDIENCES[i], {
      a: appear * (0.45 + 0.55 * lit),
      lit,
      ghost: lit === 0,
      accent: C.mint,
    })
  })

  /* ---- Question bubbles (phase 1) ---- */
  const qOut = 1 - prog(t, 2.8, 3.3)
  if (qOut > 0) {
    const m = l.manifest
    const spots = l.vertical
      ? [
          [0.04, 0.1],
          [0.5, 0.26],
          [0.12, 0.46],
          [0.48, 0.64],
          [0.2, 0.84],
        ]
      : [
          [0.04, 0.06],
          [0.4, 0.24],
          [0.08, 0.44],
          [0.44, 0.62],
          [0.14, 0.82],
        ]
    QUESTIONS.forEach((q, i) => {
      const a = easeOut(prog(t, 0.45 + i * 0.4, 0.85 + i * 0.4)) * qOut
      if (a <= 0) return
      const bx = m.x + spots[i][0] * m.w
      const by = m.y + spots[i][1] * m.h + Math.sin(t * 1.6 + i * 2) * 3 + (1 - a) * 8
      ctx.font = `500 italic 17px ${BODY}`
      const w = ctx.measureText(q).width + 60
      alpha(ctx, a)
      rr(ctx, bx, by - 22, w, 44, 22)
      ctx.fillStyle = C.panel
      ctx.fill()
      ctx.strokeStyle = C.border
      ctx.setLineDash([5, 4])
      ctx.lineWidth = 1
      ctx.stroke()
      ctx.setLineDash([])
      ctx.fillStyle = C.amber
      ctx.beginPath()
      ctx.arc(bx + 22, by, 10, 0, Math.PI * 2)
      ctx.fill()
      ctx.fillStyle = C.bgDeep
      ctx.font = `700 13px ${MONO}`
      ctx.textAlign = 'center'
      ctx.textBaseline = 'middle'
      ctx.fillText('?', bx + 22, by + 0.5)
      ctx.textAlign = 'left'
      ctx.font = `500 italic 17px ${BODY}`
      ctx.fillStyle = C.ink
      ctx.fillText(q, bx + 42, by + 1)
      ctx.textBaseline = 'alphabetic'
    })
  }

  /* ---- Terminal ---- */
  const termA = easeOut(prog(t, 2.9, 3.35))
  if (termA > 0) {
    const r = l.terminal
    alpha(ctx, termA)
    rr(ctx, r.x, r.y + (1 - termA) * 10, r.w, r.h, 12)
    ctx.fillStyle = C.bgDeep
    ctx.fill()
    ctx.strokeStyle = t > 4.75 ? C.mintDeep : C.border
    ctx.lineWidth = 1.5
    ctx.stroke()
    const cy = r.y + r.h / 2 + (1 - termA) * 10
    ctx.font = `500 16px ${MONO}`
    ctx.textBaseline = 'middle'
    const n = Math.floor(prog(t, 3.3, 4.6) * COMMAND.length)
    const typed = COMMAND.slice(0, n)
    const promptWidth = ctx.measureText('
    ctx.textBaseline = 'alphabetic'
  }

  /* ---- Manifest panel ---- */
  const panA = easeOut(prog(t, 5.0, 5.45))
  if (panA > 0) {
    const m = l.manifest
    alpha(ctx, panA)
    rr(ctx, m.x, m.y, m.w, m.h, 14)
    ctx.fillStyle = C.panel
    ctx.fill()
    ctx.strokeStyle = t > 8.0 ? C.mintDeep : C.border
    ctx.lineWidth = 1.5
    ctx.stroke()
    // header bar
    ctx.fillStyle = C.border
    ctx.fillRect(m.x, m.y + 34, m.w, 1)
    ctx.font = `500 13px ${MONO}`
    ctx.textBaseline = 'middle'
    ctx.fillStyle = C.muted
    ctx.fillText('api-contract-manifest.json', m.x + 18, m.y + 17.5)
    const legend: [string, string][] = [
      ['active', C.mint],
      ['deprecated', C.amber],
      ['removed', C.coral],
    ]
    ctx.font = `400 12px ${MONO}`
    let lx = m.x + m.w - 18
    for (let i = legend.length - 1; i >= 0; i--) {
      const [txt, col] = legend[i]
      const w = ctx.measureText(txt).width
      lx -= w
      ctx.fillStyle = C.muted
      ctx.fillText(txt, lx, m.y + 17.5)
      ctx.fillStyle = col
      ctx.beginPath()
      ctx.arc(lx - 9, m.y + 17.5, 3.5, 0, Math.PI * 2)
      ctx.fill()
      lx -= 26
    }

    // code
    ctx.font = `400 14px ${MONO}`
    const cw = ctx.measureText('M').width
    const x0 = m.x + 24
    const lh = 18
    const y0 = m.y + 34 + 14 + lh / 2
    const hl = easeOut(prog(t, 8.5, 9.1)) // highlight lifecycle & migration
    MANIFEST.forEach((line, i) => {
      const start = 5.35 + i * 0.14
      const a = easeOut(prog(t, start, start + 0.3))
      if (a <= 0) return
      const y = y0 + i * lh
      const shift = (1 - a) * 8
      // highlight band for migration fields
      if (line.tag === 'migration' && hl > 0) {
        alpha(ctx, panA * hl * 0.18)
        ctx.fillStyle = C.mint
        ctx.fillRect(m.x + 10, y - lh / 2, m.w - 20, lh)
      }
      // gutter marker
      if (line.tag) {
        alpha(ctx, panA * a)
        ctx.fillStyle = TAG_COLOR[line.tag]
        ctx.fillRect(m.x + 10, y - lh / 2 + 2, 3, lh - 4)
      }
      alpha(ctx, panA * a)
      ctx.textBaseline = 'middle'
      for (const tok of MANIFEST_TOKENS[i]) {
        ctx.fillStyle = tok.color
        ctx.fillText(tok.text, x0 + tok.col * cw + shift, y + 0.5)
      }
      // annotation chips
      if (line.note && line.tag) {
        const na = easeOut(prog(t, 8.55 + i * 0.03, 9.0 + i * 0.03))
        if (na > 0) {
          ctx.font = `700 12px ${MONO}`
          const nw = ctx.measureText(line.note).width + 18
          const lineEnd = x0 + line.text.length * cw + 14
          const nx = m.x + m.w - 16 - nw
          if (nx > lineEnd) {
            const col = TAG_COLOR[line.tag]
            alpha(ctx, panA * na)
            rr(ctx, nx + (1 - na) * 10, y - 10, nw, 20, 10)
            ctx.fillStyle = col
            ctx.fill()
            ctx.fillStyle = C.bgDeep
            ctx.fillText(line.note, nx + 9 + (1 - na) * 10, y + 0.5)
          }
          ctx.font = `400 14px ${MONO}`
        }
      }
    })
    ctx.textBaseline = 'alphabetic'
  }

  /* ---- Captions ---- */
  const cap = CAPTIONS.find((c) => t >= c.start && t < c.end) ?? CAPTIONS[0]
  const ca = Math.min(easeOut(prog(t, cap.start, cap.start + 0.4)), 1 - prog(t, cap.end - 0.3, cap.end))
  if (ca > 0) {
    const { x, y, w } = l.caption
    ctx.font = `700 26px ${DISPLAY}`
    const lines = wrap(ctx, cap.text, w)
    alpha(ctx, ca)
    ctx.fillStyle = C.ink
    lines.forEach((ln, i) => ctx.fillText(ln, x + (1 - ca) * 10, y + i * 32))
    if (cap.sub) {
      ctx.font = `400 16px ${BODY}`
      ctx.fillStyle = C.muted
      const subLines = wrap(ctx, cap.sub, w)
      subLines.forEach((ln, i) =>
        ctx.fillText(ln, x + (1 - ca) * 10, y + lines.length * 32 - 4 + i * 22),
      )
    }
  }

  master = 1
  ctx.restore()
}
).width
    const commandWidth = ctx.measureText(COMMAND).width
    const groupWidth = promptWidth + 14 + commandWidth
    const groupX = r.x + (r.w - groupWidth) / 2
    const commandX = groupX + promptWidth + 14
    ctx.fillStyle = C.mint
    ctx.fillText('
    ctx.textBaseline = 'alphabetic'
  }

  /* ---- Manifest panel ---- */
  const panA = easeOut(prog(t, 5.0, 5.45))
  if (panA > 0) {
    const m = l.manifest
    alpha(ctx, panA)
    rr(ctx, m.x, m.y, m.w, m.h, 14)
    ctx.fillStyle = C.panel
    ctx.fill()
    ctx.strokeStyle = t > 8.0 ? C.mintDeep : C.border
    ctx.lineWidth = 1.5
    ctx.stroke()
    // header bar
    ctx.fillStyle = C.border
    ctx.fillRect(m.x, m.y + 34, m.w, 1)
    ctx.font = `500 13px ${MONO}`
    ctx.textBaseline = 'middle'
    ctx.fillStyle = C.muted
    ctx.fillText('api-contract-manifest.json', m.x + 18, m.y + 17.5)
    const legend: [string, string][] = [
      ['active', C.mint],
      ['deprecated', C.amber],
      ['removed', C.coral],
    ]
    ctx.font = `400 12px ${MONO}`
    let lx = m.x + m.w - 18
    for (let i = legend.length - 1; i >= 0; i--) {
      const [txt, col] = legend[i]
      const w = ctx.measureText(txt).width
      lx -= w
      ctx.fillStyle = C.muted
      ctx.fillText(txt, lx, m.y + 17.5)
      ctx.fillStyle = col
      ctx.beginPath()
      ctx.arc(lx - 9, m.y + 17.5, 3.5, 0, Math.PI * 2)
      ctx.fill()
      lx -= 26
    }

    // code
    ctx.font = `400 14px ${MONO}`
    const cw = ctx.measureText('M').width
    const x0 = m.x + 24
    const lh = 18
    const y0 = m.y + 34 + 14 + lh / 2
    const hl = easeOut(prog(t, 8.5, 9.1)) // highlight lifecycle & migration
    MANIFEST.forEach((line, i) => {
      const start = 5.35 + i * 0.14
      const a = easeOut(prog(t, start, start + 0.3))
      if (a <= 0) return
      const y = y0 + i * lh
      const shift = (1 - a) * 8
      // highlight band for migration fields
      if (line.tag === 'migration' && hl > 0) {
        alpha(ctx, panA * hl * 0.18)
        ctx.fillStyle = C.mint
        ctx.fillRect(m.x + 10, y - lh / 2, m.w - 20, lh)
      }
      // gutter marker
      if (line.tag) {
        alpha(ctx, panA * a)
        ctx.fillStyle = TAG_COLOR[line.tag]
        ctx.fillRect(m.x + 10, y - lh / 2 + 2, 3, lh - 4)
      }
      alpha(ctx, panA * a)
      ctx.textBaseline = 'middle'
      for (const tok of MANIFEST_TOKENS[i]) {
        ctx.fillStyle = tok.color
        ctx.fillText(tok.text, x0 + tok.col * cw + shift, y + 0.5)
      }
      // annotation chips
      if (line.note && line.tag) {
        const na = easeOut(prog(t, 8.55 + i * 0.03, 9.0 + i * 0.03))
        if (na > 0) {
          ctx.font = `700 12px ${MONO}`
          const nw = ctx.measureText(line.note).width + 18
          const lineEnd = x0 + line.text.length * cw + 14
          const nx = m.x + m.w - 16 - nw
          if (nx > lineEnd) {
            const col = TAG_COLOR[line.tag]
            alpha(ctx, panA * na)
            rr(ctx, nx + (1 - na) * 10, y - 10, nw, 20, 10)
            ctx.fillStyle = col
            ctx.fill()
            ctx.fillStyle = C.bgDeep
            ctx.fillText(line.note, nx + 9 + (1 - na) * 10, y + 0.5)
          }
          ctx.font = `400 14px ${MONO}`
        }
      }
    })
    ctx.textBaseline = 'alphabetic'
  }

  /* ---- Captions ---- */
  const cap = CAPTIONS.find((c) => t >= c.start && t < c.end) ?? CAPTIONS[0]
  const ca = Math.min(easeOut(prog(t, cap.start, cap.start + 0.4)), 1 - prog(t, cap.end - 0.3, cap.end))
  if (ca > 0) {
    const { x, y, w } = l.caption
    ctx.font = `700 26px ${DISPLAY}`
    const lines = wrap(ctx, cap.text, w)
    alpha(ctx, ca)
    ctx.fillStyle = C.ink
    lines.forEach((ln, i) => ctx.fillText(ln, x + (1 - ca) * 10, y + i * 32))
    if (cap.sub) {
      ctx.font = `400 16px ${BODY}`
      ctx.fillStyle = C.muted
      const subLines = wrap(ctx, cap.sub, w)
      subLines.forEach((ln, i) =>
        ctx.fillText(ln, x + (1 - ca) * 10, y + lines.length * 32 - 4 + i * 22),
      )
    }
  }

  master = 1
  ctx.restore()
}
, groupX, cy - 10)
    ctx.fillStyle = C.ink
    ctx.fillText(typed, commandX, cy - 10)
    const typedWidth = ctx.measureText(typed).width
    const typing = t < 4.75
    if (typing && Math.floor(t * 3) % 2 === 0) {
      ctx.fillStyle = C.mint
      ctx.fillRect(commandX + typedWidth + 2, cy - 20, 8, 18)
    }
    const doneA = easeOut(prog(t, 4.7, 5.0))
    if (doneA > 0) {
      alpha(ctx, doneA)
      ctx.font = `600 13px ${MONO}`
      const msg = 'manifest v2 · deterministic JSON'
      const mw = ctx.measureText(msg).width
      const statusX = r.x + (r.w - mw) / 2
      ctx.fillStyle = C.mint
      ctx.fillText(msg, statusX, cy + 19)
      check(ctx, statusX - 16, cy + 19, 7, C.mint)
    }
    ctx.textBaseline = 'alphabetic'
  }

  /* ---- Manifest panel ---- */
  const panA = easeOut(prog(t, 5.0, 5.45))
  if (panA > 0) {
    const m = l.manifest
    alpha(ctx, panA)
    rr(ctx, m.x, m.y, m.w, m.h, 14)
    ctx.fillStyle = C.panel
    ctx.fill()
    ctx.strokeStyle = t > 8.0 ? C.mintDeep : C.border
    ctx.lineWidth = 1.5
    ctx.stroke()
    // header bar
    ctx.fillStyle = C.border
    ctx.fillRect(m.x, m.y + 34, m.w, 1)
    ctx.font = `500 13px ${MONO}`
    ctx.textBaseline = 'middle'
    ctx.fillStyle = C.muted
    ctx.fillText('api-contract-manifest.json', m.x + 18, m.y + 17.5)
    const legend: [string, string][] = [
      ['active', C.mint],
      ['deprecated', C.amber],
      ['removed', C.coral],
    ]
    ctx.font = `400 12px ${MONO}`
    let lx = m.x + m.w - 18
    for (let i = legend.length - 1; i >= 0; i--) {
      const [txt, col] = legend[i]
      const w = ctx.measureText(txt).width
      lx -= w
      ctx.fillStyle = C.muted
      ctx.fillText(txt, lx, m.y + 17.5)
      ctx.fillStyle = col
      ctx.beginPath()
      ctx.arc(lx - 9, m.y + 17.5, 3.5, 0, Math.PI * 2)
      ctx.fill()
      lx -= 26
    }

    // code
    ctx.font = `400 14px ${MONO}`
    const cw = ctx.measureText('M').width
    const x0 = m.x + 24
    const lh = 18
    const y0 = m.y + 34 + 14 + lh / 2
    const hl = easeOut(prog(t, 8.5, 9.1)) // highlight lifecycle & migration
    MANIFEST.forEach((line, i) => {
      const start = 5.35 + i * 0.14
      const a = easeOut(prog(t, start, start + 0.3))
      if (a <= 0) return
      const y = y0 + i * lh
      const shift = (1 - a) * 8
      // highlight band for migration fields
      if (line.tag === 'migration' && hl > 0) {
        alpha(ctx, panA * hl * 0.18)
        ctx.fillStyle = C.mint
        ctx.fillRect(m.x + 10, y - lh / 2, m.w - 20, lh)
      }
      // gutter marker
      if (line.tag) {
        alpha(ctx, panA * a)
        ctx.fillStyle = TAG_COLOR[line.tag]
        ctx.fillRect(m.x + 10, y - lh / 2 + 2, 3, lh - 4)
      }
      alpha(ctx, panA * a)
      ctx.textBaseline = 'middle'
      for (const tok of MANIFEST_TOKENS[i]) {
        ctx.fillStyle = tok.color
        ctx.fillText(tok.text, x0 + tok.col * cw + shift, y + 0.5)
      }
      // annotation chips
      if (line.note && line.tag) {
        const na = easeOut(prog(t, 8.55 + i * 0.03, 9.0 + i * 0.03))
        if (na > 0) {
          ctx.font = `700 12px ${MONO}`
          const nw = ctx.measureText(line.note).width + 18
          const lineEnd = x0 + line.text.length * cw + 14
          const nx = m.x + m.w - 16 - nw
          if (nx > lineEnd) {
            const col = TAG_COLOR[line.tag]
            alpha(ctx, panA * na)
            rr(ctx, nx + (1 - na) * 10, y - 10, nw, 20, 10)
            ctx.fillStyle = col
            ctx.fill()
            ctx.fillStyle = C.bgDeep
            ctx.fillText(line.note, nx + 9 + (1 - na) * 10, y + 0.5)
          }
          ctx.font = `400 14px ${MONO}`
        }
      }
    })
    ctx.textBaseline = 'alphabetic'
  }

  /* ---- Captions ---- */
  const cap = CAPTIONS.find((c) => t >= c.start && t < c.end) ?? CAPTIONS[0]
  const ca = Math.min(easeOut(prog(t, cap.start, cap.start + 0.4)), 1 - prog(t, cap.end - 0.3, cap.end))
  if (ca > 0) {
    const { x, y, w } = l.caption
    ctx.font = `700 26px ${DISPLAY}`
    const lines = wrap(ctx, cap.text, w)
    alpha(ctx, ca)
    ctx.fillStyle = C.ink
    lines.forEach((ln, i) => ctx.fillText(ln, x + (1 - ca) * 10, y + i * 32))
    if (cap.sub) {
      ctx.font = `400 16px ${BODY}`
      ctx.fillStyle = C.muted
      const subLines = wrap(ctx, cap.sub, w)
      subLines.forEach((ln, i) =>
        ctx.fillText(ln, x + (1 - ca) * 10, y + lines.length * 32 - 4 + i * 22),
      )
    }
  }

  master = 1
  ctx.restore()
}
