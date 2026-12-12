import { describe, expect, it } from 'vitest'
import { encodeGif } from './gif-export'

function decodeFirstFrame(gif: Uint8Array) {
  let offset = 13
  const packed = gif[10]
  if (packed & 0x80) offset += 3 * (2 ** ((packed & 0x07) + 1))

  while (offset < gif.length) {
    const marker = gif[offset++]
    if (marker === 0x21) {
      offset += 1
      while (offset < gif.length) {
        const size = gif[offset++]
        if (size === 0) break
        offset += size
      }
      continue
    }
    if (marker !== 0x2c) throw new Error('GIF image descriptor was not found.')
    offset += 9
    const imagePacked = gif[offset - 1]
    if (imagePacked & 0x80) offset += 3 * (2 ** ((imagePacked & 0x07) + 1))
    const minimumCodeSize = gif[offset++]
    const compressed: number[] = []
    while (offset < gif.length) {
      const size = gif[offset++]
      if (size === 0) break
      for (let index = 0; index < size; index += 1) compressed.push(gif[offset++])
    }

    const clearCode = 1 << minimumCodeSize
    const endCode = clearCode + 1
    let codeSize = minimumCodeSize + 1
    let nextCode = endCode + 1
    let dictionary: number[][] = []
    let bitOffset = 0
    const output: number[] = []
    let previous: number[] | null = null
    const reset = () => {
      dictionary = Array.from({ length: clearCode }, (_, index) => [index])
      codeSize = minimumCodeSize + 1
      nextCode = endCode + 1
      previous = null
    }
    const readCode = () => {
      let value = 0
      for (let bit = 0; bit < codeSize; bit += 1) {
        const position = bitOffset + bit
        value |= ((compressed[position >> 3] >> (position & 7)) & 1) << bit
      }
      bitOffset += codeSize
      return value
    }

    reset()
    while (bitOffset + codeSize <= compressed.length * 8) {
      const code = readCode()
      if (code === clearCode) {
        reset()
        continue
      }
      if (code === endCode) break
      const entry: number[] | undefined = dictionary[code] ?? (code === nextCode && previous
        ? [...previous, previous[0]]
        : undefined)
      if (!entry) throw new Error(`Invalid GIF LZW code: ${code}`)
      output.push(...entry)
      if (previous) {
        dictionary[nextCode] = [...previous, entry[0]]
        nextCode += 1
        if (nextCode === (1 << codeSize) && codeSize < 12) codeSize += 1
      }
      previous = entry
    }
    return output
  }
  throw new Error('GIF contains no image frames.')
}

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

  it('keeps LZW data decodable after the dictionary crosses a code-width boundary', () => {
    const width = 320
    const height = 180
    const frame = new Uint8ClampedArray(width * height * 4)
    for (let y = 0; y < height; y += 1) {
      for (let x = 0; x < width; x += 1) {
        const pixel = (y * width + x) * 4
        frame[pixel] = (x * 3 + y) & 255
        frame[pixel + 1] = (y * 5 + x) & 255
        frame[pixel + 2] = (x + y * 7) & 255
        frame[pixel + 3] = 255
      }
    }

    const decoded = decodeFirstFrame(encodeGif([frame], width, height))
    expect(decoded).toHaveLength(width * height)
    expect(decoded.slice(0, 8)).toEqual(
      Array.from({ length: 8 }, (_, index) => {
        const red = (index * 3) & 255
        const green = index & 255
        const blue = index & 255
        return ((red >> 5) << 5) | ((green >> 5) << 2) | (blue >> 6)
      }),
    )
  })

  it('rejects frames with inconsistent dimensions', () => {
    expect(() => encodeGif([new Uint8ClampedArray(4)], 2, 2)).toThrow(
      'Every GIF frame must match the declared dimensions.',
    )
  })
})
