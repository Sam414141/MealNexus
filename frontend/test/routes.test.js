import assert from 'node:assert/strict'
import { after, before, test } from 'node:test'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'
import { createServer } from 'vite'

let server
let App

before(async () => {
  server = await createServer({ server: { middlewareMode: true, hmr: false } })
  App = (await server.ssrLoadModule('/src/App.jsx')).default
})
after(() => server?.close())

for (const [path, heading] of [
  ['/signin', 'MealNexus'],
  ['/register', 'Create account'],
  ['/customer/dashboard', 'Customer dashboard'],
  ['/customer/plans', 'Meal Subscription Plans'],
  ['/customer/calendar', 'Meal Calendar'],
  ['/customer/checkout/standard', 'Subscription Checkout'],
  ['/admin/payments', 'Counter payments'],
  ['/admin/scheduling', 'Scheduling &amp; Credit Review'],
  ['/missing', 'Page not found'],
]) {
  test(`renders ${path}`, () => {
    const html = renderToStaticMarkup(
      createElement(MemoryRouter, { initialEntries: [path] }, createElement(App)),
    )
    assert.ok(html.includes(`<h1>${heading}</h1>`))
    if (path === '/signin') {
      assert.match(html, /Sign in to your account/)
      assert.match(html, /type="password"/)
      assert.match(html, /href="\/register"/)
    }
  })
}
