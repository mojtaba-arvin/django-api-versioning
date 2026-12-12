import {
  FORMATS,
  POSTER_TIME,
  SCENE_DURATION,
  drawScene,
  ensureSceneFonts,
  type SceneFormat,
} from './manifest-scene'

export interface GifOptions {
  format: SceneFormat
  /** Output scale relative to the logical scene size (1 = 1280×720 / 1080×1080). */
  scale: number
  fps: number
  onProgress?: (fraction: number) => void
  signal?: AbortSignal
}

export interface GifResult {
  blob: Blob
  width: number
  height: number
  frames: number
}

const tick = () => new Promise<void>((r) => setTimeout(r, 0))

/**
 * Renders the scene frame by frame and encodes a looping GIF entirely in the
 * browser. Uses one shared palette (sampled across the timeline) so colors stay
 * stable, and marks unchanged pixels transparent so static areas compress well.
 * The loop starts on the finished diagram so the first frame works as a thumbnail.
 */
export async function exportSceneGif(opts: GifOptions): Promise<GifResult> {
  const { GIFEncoder, quantize, applyPalette } = await import('gifenc')
  await ensureSceneFonts()

  const base = FORMATS[opts.format]
  const width = Math.round(base.width * opts.scale)
  const height = Math.round(base.height * opts.scale)
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const ctx = canvas.getContext('2d', { willReadFrequently: true })
  if (!ctx) throw new Error('Canvas 2D is not available in this browser.')

  const render = (t: number) => {
    ctx.setTransform(opts.scale, 0, 0, opts.scale, 0, 0)
    drawScene(ctx, t, opts.format)
    return ctx.getImageData(0, 0, width, height).data
  }

  // GIF delays are stored in 1/100 s, so derive the real frame time from that.
  const delayCs = Math.max(2, Math.round(100 / opts.fps))
  const frameSec = delayCs / 100
  const frames = Math.round(SCENE_DURATION / frameSec)

  // 1) Shared palette from samples across every phase.
  const sampleTimes = [1.6, 3.9, 6.2, 7.8, 9.8, 12.4, 14.6]
  const stride = 3
  const perSample = Math.ceil((width * height) / stride)
  const pool = new Uint8Array(perSample * 4 * sampleTimes.length)
  let o = 0
  for (const st of sampleTimes) {
    const px = render(st)
    for (let p = 0; p < width * height; p += stride) {
      const i = p * 4
      pool[o++] = px[i]
      pool[o++] = px[i + 1]
      pool[o++] = px[i + 2]
      pool[o++] = 255
    }
    await tick()
  }
  const palette = quantize(pool.subarray(0, o), 255) as [number, number, number][]
  const transparentIndex = palette.length
  const gifPalette = [...palette, [255, 0, 255] as [number, number, number]]

  // 2) Encode frames.
  const enc = GIFEncoder()
  let prev: Uint8Array | null = null
  const diff = new Uint8Array(width * height)

  for (let f = 0; f < frames; f++) {
    if (opts.signal?.aborted) throw new DOMException('Export cancelled', 'AbortError')
    const t = (POSTER_TIME + f * frameSec) % SCENE_DURATION
    const index = applyPalette(render(t), palette)
    if (!prev) {
      enc.writeFrame(index, width, height, { palette: gifPalette, delay: delayCs * 10, repeat: 0 })
    } else {
      for (let p = 0; p < index.length; p++) {
        diff[p] = index[p] === prev[p] ? transparentIndex : index[p]
      }
      enc.writeFrame(diff, width, height, {
        delay: delayCs * 10,
        transparent: true,
        transparentIndex,
        dispose: 1,
      })
    }
    prev = index
    opts.onProgress?.((f + 1) / frames)
    if (f % 2 === 1) await tick()
  }

  enc.finish()
  const encoded = enc.bytes()
  const buffer = new ArrayBuffer(encoded.byteLength)
  new Uint8Array(buffer).set(encoded)
  const blob = new Blob([buffer], { type: 'image/gif' })
  return { blob, width, height, frames }
}
