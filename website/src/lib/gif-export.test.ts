import { describe, expect, it, vi } from 'vitest'
import { exportSceneGif } from './gif-export'

vi.mock('./manifest-scene', () => ({
  FORMATS: {
    wide: { width: 8, height: 4, label: '16:9', hint: 'test' },
    square: { width: 4, height: 4, label: '1:1', hint: 'test' },
  },
  POSTER_TIME: 0,
  SCENE_DURATION: 1,
  drawScene: vi.fn(),
  ensureSceneFonts: vi.fn().mockResolvedValue(undefined),
}))

describe('exportSceneGif', () => {
  it('creates a full-color GIF with the requested dimensions and frame rate', async () => {
    const pixels = new Uint8ClampedArray(8 * 4 * 4)
    for (let index = 0; index < pixels.length; index += 4) {
      const pixel = index / 4
      pixels[index] = (pixel * 37) & 255
      pixels[index + 1] = (pixel * 71) & 255
      pixels[index + 2] = (pixel * 19) & 255
      pixels[index + 3] = 255
    }
    const context = {
      setTransform: vi.fn(),
      getImageData: vi.fn(() => ({ data: pixels })),
    }
    vi.spyOn(document, 'createElement').mockImplementation((tagName: string) => {
      if (tagName === 'canvas') {
        return {
          width: 0,
          height: 0,
          getContext: () => context,
        } as unknown as HTMLCanvasElement
      }
      throw new Error(`Unexpected element: ${tagName}`)
    })

    const progress: number[] = []
    const result = await exportSceneGif({
      format: 'wide',
      scale: 1,
      fps: 10,
      onProgress: (fraction) => progress.push(fraction),
    })
    const bytes = new Uint8Array(await result.blob.arrayBuffer())

    expect(result.width).toBe(8)
    expect(result.height).toBe(4)
    expect(result.frames).toBe(10)
    expect(result.blob.type).toBe('image/gif')
    expect(String.fromCharCode(...bytes.slice(0, 6))).toBe('GIF89a')
    expect(bytes.at(-1)).toBe(0x3b)
    expect(progress.at(-1)).toBe(1)
    expect(context.getImageData).toHaveBeenCalledTimes(17)
  })
})
