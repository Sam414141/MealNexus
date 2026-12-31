import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { after, before, test } from 'node:test'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'

let server
let FoodPhoto
let foodPhotoUrl
let FoodCard

before(async () => {
  server = await createServer({
    server: { middlewareMode: true, hmr: false },
    ssr: {
      noExternal: ['react-router-dom', 'react-router'],
      resolve: { conditions: ['module', 'module-sync', 'node', 'development|production'] },
    },
  })
  const photoModule = await server.ssrLoadModule('/src/customer/FoodPhoto.jsx')
  FoodPhoto = photoModule.default
  foodPhotoUrl = photoModule.foodPhotoUrl
  FoodCard = (await server.ssrLoadModule('/src/customer/FoodMenu.jsx')).FoodCard
})
after(() => server?.close())

test('foodPhotoUrl returns empty string when photoId is missing', () => {
  assert.equal(foodPhotoUrl(null), '')
  assert.equal(foodPhotoUrl(''), '')
  assert.match(foodPhotoUrl('0123456789abcdef0123456789abcdef'), /\/menu\/photos\/0123456789abcdef0123456789abcdef$/)
})

test('FoodPhoto renders lazy img when source is provided', () => {
  const html = renderToStaticMarkup(createElement(FoodPhoto, { source: 'http://localhost:8000/api/menu/photos/abc' }))
  assert.match(html, /class="food-visual"/)
  assert.doesNotMatch(html, /food-photo-missing/)
  assert.match(html, /<img[^>]*src="http:\/\/localhost:8000\/api\/menu\/photos\/abc"[^>]*loading="lazy"/)
})

test('FoodPhoto renders placeholder icon and missing class when source is empty', () => {
  const html = renderToStaticMarkup(createElement(FoodPhoto, { source: '', className: 'food-side-photo', iconSize: 20 }))
  assert.match(html, /food-visual food-side-photo food-photo-missing/)
  assert.doesNotMatch(html, /<img/)
  assert.match(html, /<svg[^>]*aria-hidden="true"/)
})

test('FoodCard handles photo and missing-photo items consistently', () => {
  const withPhoto = renderToStaticMarkup(createElement(FoodCard, {
    daily: true,
    item: {
      id: 1, name: 'Veg Thali', description: 'Homestyle lunch', category: 'Thali',
      price_rupees: 90, subscription_lunch: true, available: true,
      photo_id: '0123456789abcdef0123456789abcdef',
    },
  }))
  assert.match(withPhoto, /food-visual food-visual-thali/)
  assert.match(withPhoto, /<img/)

  const missingPhoto = renderToStaticMarkup(createElement(FoodCard, {
    item: {
      id: 2, name: 'Dal Tadka', description: 'Yellow dal', category: 'Dal &amp; Rice',
      price_rupees: 60, subscription_lunch: false, available: true, photo_id: null,
    },
  }))
  assert.match(missingPhoto, /food-visual food-photo-missing/)
  assert.doesNotMatch(missingPhoto, /<img/)
})

test('food.css defines responsive aspect ratios and portrait contain framing', () => {
  const css = readFileSync(new URL('../src/customer/food.css', import.meta.url), 'utf8')
  assert.match(css, /\.food-visual\s*\{[^}]*aspect-ratio:16\/10/)
  assert.match(css, /\.food-visual\s+img\s*\{[^}]*object-fit:cover/)
  assert.match(css, /\.food-visual\.food-photo-portrait\s+img\s*\{[^}]*object-fit:contain/)
  assert.match(css, /@media\(max-width:850px\)\s*\{[^}]*\.food-visual\s*\{[^}]*aspect-ratio:4\/3/)
  assert.match(css, /@media\(max-width:540px\)\s*\{[\s\S]*\.food-visual\s*\{[^}]*aspect-ratio:4\/3/)
  assert.match(css, /@media\(max-width:540px\)\s*\{[\s\S]*\.food-visual\.food-photo-missing\s*\{[^}]*height:112px/)
  assert.match(css, /@media\(max-width:540px\)\s*\{[\s\S]*\.food-side-photo\.food-photo-missing\s*\{[^}]*height:88px/)
})

test('add-on cards retain columns and show the full photo in the menu and editor preview', () => {
  const css = readFileSync(new URL('../src/customer/food.css', import.meta.url), 'utf8')
  assert.match(css, /\.food-side-grid\s*\{[^}]*repeat\(auto-fill,/)
  assert.match(css, /\.food-side-photo\s*\{[^}]*aspect-ratio:4\/3/)
  assert.match(css, /\.food-side-photo img,\.dish-crop-addon img\s*\{[^}]*object-fit:contain/)
})
