import assert from 'node:assert/strict'
import { test } from 'node:test'
import qrcode from 'qrcode-generator'
import jsQR from 'jsqr'

test('attendance QR round trips through the local encoder and decoder', () => {
  const token = 'MNQR-' + 'SyntheticCodeForTestingOnly'.padEnd(43, 'A')
  const qr = qrcode(0, 'M')
  qr.addData(token)
  qr.make()
  const scale = 6
  const margin = 4
  const width = (qr.getModuleCount() + margin * 2) * scale
  const pixels = new Uint8ClampedArray(width * width * 4).fill(255)
  for (let row = 0; row < qr.getModuleCount(); row++) {
    for (let col = 0; col < qr.getModuleCount(); col++) {
      if (!qr.isDark(row, col)) continue
      for (let y = 0; y < scale; y++) {
        for (let x = 0; x < scale; x++) {
          const index = (((row + margin) * scale + y) * width + (col + margin) * scale + x) * 4
          pixels[index] = pixels[index + 1] = pixels[index + 2] = 0
        }
      }
    }
  }
  assert.match(qr.createDataURL(scale, margin * scale), /^data:image\/gif;base64,/)
  assert.equal(jsQR(pixels, width, width, { inversionAttempts: 'dontInvert' })?.data, token)
})
