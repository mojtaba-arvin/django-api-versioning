export type GifFrame = Uint8ClampedArray

const palette = (() => {
  const colors = new Uint8Array(256 * 3)
  for (let i = 0; i < 256; i += 1) {
    colors[i * 3] = Math.round(((i >> 5) & 7) * 255 / 7)
    colors[i * 3 + 1] = Math.round(((i >> 2) & 7) * 255 / 7)
    colors[i * 3 + 2] = Math.round((i & 3) * 255 / 3)
  }
  return colors
})()

function quantize(frame: GifFrame): Uint8Array {
  const pixels = new Uint8Array(frame.length / 4)
  for (let source = 0, target = 0; source < frame.length; source += 4, target += 1) {
    pixels[target] = ((frame[source] >> 5) << 5) | ((frame[source + 1] >> 5) << 2) | (frame[source + 2] >> 6)
  }
  return pixels
}

function lzw(indices: Uint8Array): Uint8Array {
  const clear = 256
  const end = 257
  let codeSize = 9
  let nextCode = 258
  let dictionary = new Map<number, number>()
  const bytes: number[] = []
  let accumulator = 0
  let bitCount = 0

  const emit = (code: number) => {
    accumulator |= code << bitCount
    bitCount += codeSize
    while (bitCount >= 8) {
      bytes.push(accumulator & 255)
      accumulator >>>= 8
      bitCount -= 8
    }
  }

  emit(clear)
  if (indices.length > 0) {
    let prefix = indices[0]
    for (let i = 1; i < indices.length; i += 1) {
      const value = indices[i]
      const key = (prefix << 8) | value
      const found = dictionary.get(key)
      if (found !== undefined) {
        prefix = found
        continue
      }

      emit(prefix)
      if (nextCode < 4096) {
        dictionary.set(key, nextCode)
        nextCode += 1
        // The decoder is one dictionary entry behind the encoder when it reads a code.
        // Grow the code width only after the next entry crosses the current limit.
        if (nextCode > (1 << codeSize) && codeSize < 12) codeSize += 1
      } else {
        emit(clear)
        dictionary = new Map<number, number>()
        codeSize = 9
        nextCode = 258
      }
      prefix = value
    }
    emit(prefix)
  }
  emit(end)
  if (bitCount > 0) bytes.push(accumulator & 255)
  return new Uint8Array(bytes)
}

function word(value: number): number[] {
  return [value & 255, (value >> 8) & 255]
}

function subBlocks(data: Uint8Array): number[] {
  const output: number[] = []
  for (let offset = 0; offset < data.length; offset += 255) {
    const chunk = data.subarray(offset, Math.min(offset + 255, data.length))
    output.push(chunk.length, ...chunk)
  }
  output.push(0)
  return output
}

export function encodeGif(
  frames: GifFrame[],
  width: number,
  height: number,
  delayMs = 100,
): Uint8Array {
  if (!frames.length) throw new Error('At least one GIF frame is required.')
  if (width < 1 || height < 1 || width > 65535 || height > 65535) {
    throw new Error('GIF dimensions must be between 1 and 65535 pixels.')
  }
  const expectedLength = width * height * 4
  if (frames.some((frame) => frame.length !== expectedLength)) {
    throw new Error('Every GIF frame must match the declared dimensions.')
  }

  const output: number[] = [
    71, 73, 70, 56, 57, 97,
    ...word(width), ...word(height),
    0xf7, 0, 0,
    ...palette,
    0x21, 0xff, 0x0b,
    78, 69, 84, 83, 67, 65, 80, 69, 50, 46, 48,
    3, 1, 0, 0, 0,
  ]
  const delay = Math.max(2, Math.round(delayMs / 10))

  for (const frame of frames) {
    output.push(
      0x21, 0xf9, 0x04, 0x00,
      ...word(delay),
      0x00, 0x00,
      0x2c,
      0, 0, 0, 0,
      ...word(width), ...word(height),
      0x00,
      0x08,
      ...subBlocks(lzw(quantize(frame))),
    )
  }
  output.push(0x3b)
  return new Uint8Array(output)
}
