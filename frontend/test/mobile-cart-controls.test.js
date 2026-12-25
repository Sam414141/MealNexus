import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { after, before, test } from 'node:test'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'

let server
let CartQuantityControl
let MobileCartBar

before(async () => {
  server = await createServer({
    server: { middlewareMode: true, hmr: false, ws: false },
    ssr: {
      noExternal: ['react-router-dom', 'react-router'],
      resolve: { conditions: ['module', 'module-sync', 'node', 'development|production'] },
    },
  })
  CartQuantityControl = (await server.ssrLoadModule('/src/customer/CartQuantityControl.jsx')).default
  MobileCartBar = (await server.ssrLoadModule('/src/customer/MobileCartBar.jsx')).default
})

after(() => server?.close())

test('CartQuantityControl renders accessible stepper buttons and quantity readout', () => {
  const html = renderToStaticMarkup(createElement(CartQuantityControl, {
    name: 'Veg Thali',
    quantity: 3,
    onDecrease: () => {},
    onIncrease: () => {},
  }))
  assert.match(html, /role="group" aria-label="Quantity for Veg Thali"/)
  assert.match(html, /aria-label="Remove one Veg Thali"/)
  assert.match(html, /aria-label="Add one Veg Thali"/)
  assert.match(html, /aria-live="polite">3</)
  assert.doesNotMatch(html, /disabled=""/)
})

test('CartQuantityControl disables buttons at min, max, or unavailable states', () => {
  const atMin = renderToStaticMarkup(createElement(CartQuantityControl, {
    name: 'Dal',
    quantity: 0,
    onDecrease: () => {},
    onIncrease: () => {},
  }))
  assert.match(atMin, /aria-label="Remove one Dal" disabled=""/)

  const atMax = renderToStaticMarkup(createElement(CartQuantityControl, {
    name: 'Roti',
    quantity: 20,
    max: 20,
    onDecrease: () => {},
    onIncrease: () => {},
  }))
  assert.match(atMax, /aria-label="Add one Roti" disabled=""/)

  const unavailable = renderToStaticMarkup(createElement(CartQuantityControl, {
    name: 'Lassi',
    quantity: 1,
    canAdd: false,
    onDecrease: () => {},
    onIncrease: () => {},
  }))
  assert.match(unavailable, /aria-label="Add one Lassi" disabled=""/)
})

test('MobileCartBar displays order total clearly above sticky checkout action', () => {
  const single = renderToStaticMarkup(createElement(MobileCartBar, {
    itemCount: 1,
    totalRupees: 140,
    onAction: () => {},
  }))
  assert.match(single, /role="region" aria-label="Cart total and checkout"/)
  assert.match(single, /Order total · 1 item/)
  assert.match(single, /₹140/)
  assert.match(single, /View cart &amp; checkout/)
  assert.ok(single.indexOf('food-cart-bar-summary') < single.indexOf('<button'))

  const checkout = renderToStaticMarkup(createElement(MobileCartBar, {
    itemCount: 4,
    totalRupees: 520,
    actionLabel: 'Place regular order',
    disabled: true,
    onAction: () => {},
  }))
  assert.match(checkout, /Order total · 4 items/)
  assert.match(checkout, /₹520/)
  assert.match(checkout, /Place regular order/)
  assert.match(checkout, /disabled=""/)
})

test('food.css enlarges mobile quantity targets and stacks sticky cart bar', () => {
  const css = readFileSync(new URL('../src/customer/food.css', import.meta.url), 'utf8')
  assert.match(css, /\.portal\s+\.cart-quantity\s+button\s*\{[^}]*touch-action:manipulation/)
  assert.match(css, /\.portal\s+\.cart-quantity\s+button:focus-visible/)
  assert.match(css, /@media\(max-width:850px\)\s*\{[\s\S]*\.food-cart-bar\s*\{[^}]*flex-direction:column/)
  assert.match(css, /@media\(max-width:850px\)\s*\{[\s\S]*\.portal\s+\.food-cart-bar\s+button\s*\{[^}]*width:100%/)
  assert.match(css, /@media\(max-width:850px\)\s*\{[\s\S]*\.portal\s+\.cart-quantity\s+button\s*\{[^}]*min-width:44px;[^}]*min-height:44px/)
  assert.match(css, /@media\(max-width:850px\)\s*\{[\s\S]*scroll-margin-bottom:calc\(140px/)
  assert.match(css, /@media\(max-width:540px\)\s*\{[\s\S]*\.portal\s+\.cart-quantity\s+button\s*\{[^}]*min-width:48px;[^}]*min-height:48px/)
})
