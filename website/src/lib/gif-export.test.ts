import { describe, expect, it } from 'vitest'
import { encodeGif } from './gif-export'

describe('encodeGif', () => {
  it('creates a looping GIF89a with the requested dimensions and frames', () => {
    const width = 2
    const height = 2
    const frame = new Uint8ClampedArray([
      255, 0, 0, 255, 0, 255, 0, 255,
      0, 0, 255, 255, 255, 255, 255, 255,
    ])
    const gif = encodeGif([frame, frame], width, height, 120)

    expect(String.fromCharCode(...gif.slice(0, 6))).toBe('GIF89a')
    expect(gif[6]).toBe(width)
    expect(gif[8]).toBe(height)
    expect(gif[gif.length - 1]).toBe(0x3b)
    expect(gif.filter((byte) => byte === 0x2c).length).toBeGreaterThanOrEqual(2)
  })

  it('rejects frames with inconsistent dimensions', () => {
    expect(() => encodeGif([new Uint8ClampedArray(4)], 2, 2)).toThrow(
      'Every GIF frame must match the declared dimensions.',
    )
  })
})
