import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { after, before, test } from 'node:test'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'

let server
let ATTENDANCE_RESULTS
let QR_TOKEN_PATTERN
let classifyCameraError
let AttendanceScanner
let ToastProvider

before(async () => {
  server = await createServer({
    server: { middlewareMode: true, hmr: false, ws: false },
    ssr: {
      noExternal: ['react-router-dom', 'react-router'],
      resolve: { conditions: ['module', 'module-sync', 'node', 'development|production'] },
    },
  })
  const feedback = await server.ssrLoadModule('/src/staff/qrFeedback.js')
  ATTENDANCE_RESULTS = feedback.ATTENDANCE_RESULTS
  QR_TOKEN_PATTERN = feedback.QR_TOKEN_PATTERN
  classifyCameraError = feedback.classifyCameraError
  AttendanceScanner = (await server.ssrLoadModule('/src/staff/AttendanceScanner.jsx')).default
  ToastProvider = (await server.ssrLoadModule('/src/feedback/ToastProvider.jsx')).ToastProvider
})

after(() => server?.close())

test('classifyCameraError gives actionable messages per camera failure type', () => {
  assert.equal(classifyCameraError({ name: 'NotAllowedError' }).title, 'Camera permission blocked')
  assert.equal(classifyCameraError({ name: 'PermissionDeniedError' }).title, 'Camera permission blocked')
  assert.equal(classifyCameraError({ name: 'NotFoundError' }).title, 'No camera detected')
  assert.equal(classifyCameraError({ name: 'NotReadableError' }).title, 'Camera is busy')
  assert.equal(classifyCameraError({ name: 'SecurityError' }).title, 'Secure connection required')
  assert.equal(classifyCameraError({}, false).title, 'Secure connection required')
  assert.equal(classifyCameraError(new Error('unknown')).title, 'Camera unavailable')
})

test('ATTENDANCE_RESULTS clearly explains expired, unrecognized, and duplicate QR scans', () => {
  assert.match(ATTENDANCE_RESULTS.invalid_qr[0], /Expired or invalid QR/)
  assert.match(ATTENDANCE_RESULTS.invalid_qr[1], /2 minutes/)
  assert.match(ATTENDANCE_RESULTS.invalid_qr_format[0], /Unrecognized QR/)
  assert.match(ATTENDANCE_RESULTS.duplicate_scan[0], /already scanned/)
  assert.match(ATTENDANCE_RESULTS.already_verified[1], /already recorded/)
  assert.ok(QR_TOKEN_PATTERN.test('MNQR-' + 'A'.repeat(43)))
  assert.equal(QR_TOKEN_PATTERN.test('not-a-valid-qr'), false)
})

test('AttendanceScanner renders manual verification shortcut when provided', () => {
  const withShortcut = renderToStaticMarkup(
    createElement(ToastProvider, null,
      createElement(AttendanceScanner, { onScan: () => {}, onUseManual: () => {}, busy: false })),
  )
  assert.match(withShortcut, /Start camera/)
  assert.match(withShortcut, /Use manual verification/)

  const withoutShortcut = renderToStaticMarkup(
    createElement(ToastProvider, null,
      createElement(AttendanceScanner, { onScan: () => {}, busy: false })),
  )
  assert.match(withoutShortcut, /Start camera/)
  assert.doesNotMatch(withoutShortcut, /Use manual verification/)
})

test('staff.css styles duplicate/error alerts, focus states, and mobile manual button', () => {
  const css = readFileSync(new URL('../src/staff/staff.css', import.meta.url), 'utf8')
  assert.match(css, /\.staff-scanner-alert\.is-duplicate\s*\{/)
  assert.match(css, /\.staff-scanner-alert\.is-error\s*\{/)
  assert.match(css, /\.staff-manual-shortcut:focus-visible/)
  assert.match(css, /@media\(max-width:900px\)\s*\{[\s\S]*\.staff-manual-shortcut\s*\{[^}]*min-height:44px/)
})
