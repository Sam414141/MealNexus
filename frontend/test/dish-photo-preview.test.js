import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { after, before, test } from 'node:test'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'

let server
let DishPhotoPreview
let FoodPhoto

before(async () => {
  server = await createServer({
    server: { middlewareMode: true, hmr: false, ws: false },
    ssr: {
      noExternal: ['react-router-dom', 'react-router'],
      resolve: { conditions: ['module', 'module-sync', 'node', 'development|production'] },
    },
  })
  DishPhotoPreview = (await server.ssrLoadModule('/src/admin/DishPhotoPreview.jsx')).default
  FoodPhoto = (await server.ssrLoadModule('/src/customer/FoodPhoto.jsx')).default
})

after(() => server?.close())

test('renders desktop 16:10 and mobile 4:3 crop previews for a saved photo', () => {
  const html = renderToStaticMarkup(createElement(DishPhotoPreview, {
    source: 'http://127.0.0.1:8002/api/menu/photos/0123456789abcdef0123456789abcdef',
    name: 'Paneer Thali',
    category: 'Thali',
    priceRupees: '140',
    subscriptionLunch: true,
    status: 'saved',
    onReplace: () => {},
    onRemove: () => {},
  }))
  assert.match(html, /Desktop menu card \(16:10\)/)
  assert.match(html, /Mobile menu crop \(4:3\)/)
  assert.match(html, /dish-crop-desktop food-visual-thali/)
  assert.match(html, /dish-crop-mobile food-visual-thali/)
  assert.match(html, /Saved photo/)
  assert.match(html, /1 credit · ₹140 regular/)
  assert.match(html, /Replace photo/)
  assert.match(html, /Remove photo/)
  assert.doesNotMatch(html, /Restore saved photo/)
})

test('shows undo and unsaved status when a saved photo is replaced or removed', () => {
  const replaced = renderToStaticMarkup(createElement(DishPhotoPreview, {
    source: 'data:image/png;base64,iVBORw0KGgo=',
    name: 'Dal Tadka',
    category: 'Dal & Rice',
    priceRupees: '90',
    status: 'replaced',
    onReplace: () => {},
    onRemove: () => {},
    onUndo: () => {},
  }))
  assert.match(replaced, /Replacement ready \(unsaved\)/)
  assert.match(replaced, /Restore saved photo/)
  assert.match(replaced, /Replace photo/)

  const removed = renderToStaticMarkup(createElement(DishPhotoPreview, {
    source: '',
    name: 'Dal Tadka',
    category: 'Breads & Sides',
    priceRupees: '40',
    status: 'removed',
    onReplace: () => {},
    onUndo: () => {},
  }))
  assert.match(removed, /Removed \(unsaved\)/)
  assert.match(removed, /Daily Menu add-on \(4:3\)/)
  assert.match(removed, /dish-crop-mobile dish-crop-addon/)
  assert.match(removed, /Choose photo/)
  assert.match(removed, /Restore saved photo/)
  assert.doesNotMatch(removed, /Remove photo/)
  assert.match(removed, /food-photo-missing/)
})

test('empty preview omits Remove photo and uses fallback icons', () => {
  const html = renderToStaticMarkup(createElement(DishPhotoPreview, {
    source: '',
    status: 'empty',
    onReplace: () => {},
  }))
  assert.match(html, /No photo/)
  assert.match(html, /Untitled dish/)
  assert.match(html, /Choose photo/)
  assert.doesNotMatch(html, /Remove photo/)
  assert.doesNotMatch(html, /<img\b/)
})

test('FoodPhoto accepts optional onOrientation callback without changing output', () => {
  const html = renderToStaticMarkup(createElement(FoodPhoto, {
    source: 'http://127.0.0.1:8002/api/menu/photos/0123456789abcdef0123456789abcdef',
    onOrientation: () => {},
  }))
  assert.match(html, /<img\b/)
  assert.doesNotMatch(html, /food-photo-missing/)
})

test('food.css locks preview crop ratios and mobile responsive rules', () => {
  const css = readFileSync(new URL('../src/customer/food.css', import.meta.url), 'utf8')
  assert.match(css, /\.dish-crop-desktop\s*\{[^}]*aspect-ratio:16\/10/)
  assert.match(css, /\.dish-crop-mobile\s*\{[^}]*aspect-ratio:4\/3/)
  assert.match(css, /@media\(max-width:850px\)\s*\{[\s\S]*\.dish-preview-panel\s+\.dish-crop-desktop\s*\{[^}]*aspect-ratio:16\/10/)
  assert.match(css, /@media\(max-width:850px\)\s*\{[\s\S]*\.portal\s+\.dish-preview-actions\s+button\s*\{[^}]*min-height:44px/)
  assert.match(css, /@media\(max-width:540px\)\s*\{[\s\S]*\.dish-preview-grid\s*\{[^}]*grid-template-columns:1fr/)
})
