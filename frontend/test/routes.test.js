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
  ['/signin', 'Sign in'],
  ['/register', 'Register'],
  ['/customer/dashboard', 'Customer dashboard'],
  ['/missing', 'Page not found'],
]) {
  test(`renders ${path}`, () => {
    const html = renderToStaticMarkup(
      createElement(MemoryRouter, { initialEntries: [path] }, createElement(App)),
    )
    assert.ok(html.includes(`<h1>${heading}</h1>`))
  })
}
