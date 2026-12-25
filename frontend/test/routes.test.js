import assert from 'node:assert/strict'
import { after, before, test } from 'node:test'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'

let server
let App
let MemoryRouter

before(async () => {
  // Keep the router in the same SSR module graph on every Node version.
  server = await createServer({
    server: { middlewareMode: true, hmr: false },
    ssr: {
      noExternal: ['react-router-dom', 'react-router'],
      resolve: { conditions: ['module', 'module-sync', 'node', 'development|production'] },
    },
  })
  MemoryRouter = (await server.ssrLoadModule('react-router-dom')).MemoryRouter
  App = (await server.ssrLoadModule('/src/App.jsx')).default
})
after(() => server?.close())

for (const [path, heading] of [
  ['/signin', 'MealNexus'],
  ['/register', 'Create account'],
  ['/forgot-password', 'Forgot password'],
  ['/reset-password', 'Reset password'],
  ['/verify-email', 'Verify email'],
  ['/customer/profile', 'Profile'],
  ['/account/security', 'Account security'],
  ['/customer/notifications', 'Notifications'],
  ['/customer/dashboard', 'Customer dashboard'],
  ['/customer/plans', 'Meal Subscription Plans'],
  ['/customer/calendar', 'Meal Calendar'],
  ['/customer/calendar/1/2026-12-19', 'Meal Details &amp; Service Preference'],
  ['/customer/menu', 'Today&#x27;s Daily Menu'],
  ['/customer/orders', 'Regular Food Order &amp; Cart'],
  ['/customer/history', 'Meal &amp; Order History'],
  ['/customer/purchase-history', 'Purchase History'],
  ['/customer/checkout/standard', 'Subscription Checkout'],
  ['/admin/payments', 'Counter payments'],
  ['/admin/scheduling', 'Scheduling &amp; Credit Review'],
  ['/admin/menu', 'Menu &amp; Daily Menu Management'],
  ['/admin/orders', 'Regular food orders'],
  ['/admin/dashboard', 'Admin Overview Dashboard'],
  ['/admin/staff', 'User &amp; Staff Management'],
  ['/admin/plans', 'Plans &amp; Subscriptions'],
  ['/admin/timings', 'Meal Service Timing Settings'],
  ['/admin/delivery', 'Tiffin Delivery Settings'],
  ['/admin/inventory', 'Payments, Inventory &amp; Reports'],
  ['/admin/reports', 'Payments, Inventory &amp; Reports'],
  ['/admin/refunds', 'Refund requests'],
  ['/staff/kitchen', 'Kitchen Preparation Queue'],
  ['/staff/attendance', 'Meal Attendance Verification'],
  ['/staff/handover', 'Takeaway &amp; Tiffin Handover'],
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
      assert.doesNotMatch(html, /Integrated Mess Management|Access your Customer, Staff, or Admin workspace|workspace opens automatically/)
      assert.doesNotMatch(html, /signin-error/)
    }
    if (path === '/forgot-password') {
      assert.match(html, /Email Address/)
      assert.match(html, /type="email"/)
      assert.match(html, /name="identifier"/)
      assert.doesNotMatch(html, /Email or Mobile Number/)
    }
  })
}
