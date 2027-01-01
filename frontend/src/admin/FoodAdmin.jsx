import ResponsiveTable from '../ResponsiveTable'
import { useEffect, useRef, useState } from 'react'
import { useToastMessage } from '../feedback/ToastProvider'
import { api } from '../api/client'
import usePortalData from '../api/usePortalData'
import { formatDate, rupees } from '../customer/subscriptionUtils'
import AdminSidebar from './AdminSidebar'
import DishPhotoPreview from './DishPhotoPreview'
import FoodPhoto, { foodPhotoUrl } from '../customer/FoodPhoto'
import '../customer/customer.css'
import '../customer/subscriptions.css'
import '../customer/food.css'

const categories = ['Thali', 'Curry', 'Dal & Rice', 'Breads & Sides', 'Beverage']
const menuLabels = { subscription: 'Subscription Menu', regular: 'Regular Menu' }
const blankItem = { name: '', description: '', category: 'Thali', price_rupees: '', subscription_lunch: false }

export function MenuAdmin() {
  const [date, setDate] = useState('')
  const [menuType, setMenuType] = useState('regular')
  const menuLabel = menuLabels[menuType]
  const params = new URLSearchParams({ menu_type: menuType })
  if (date) params.set('service_date', date)
  const { data, setData, error, setError, handleError, refresh } = usePortalData('/admin/menu?' + params, 'admin')
  const [selected, setSelected] = useState([])
  const [unavailable, setUnavailable] = useState([])
  const [editing, setEditing] = useState(null)
  const [draft, setDraft] = useState(blankItem)
  const [busy, setBusy] = useState(false)
  const [photoData, setPhotoData] = useState(undefined)
  const [photoPreview, setPhotoPreview] = useState('')
  const [savedPhotoUrl, setSavedPhotoUrl] = useState('')
  const [readingPhoto, setReadingPhoto] = useState(false)
  const photoInputRef = useRef(null)
  const showNotice = useToastMessage()
  const publishedItems = data?.items
  const photoStatus = typeof photoData === 'string'
    ? (savedPhotoUrl ? 'replaced' : 'new')
    : photoData === null
      ? (savedPhotoUrl ? 'removed' : 'empty')
      : (savedPhotoUrl ? 'saved' : 'empty')

  useEffect(() => {
    setSelected(publishedItems?.map(item => item.id) || [])
    setUnavailable(publishedItems?.filter(item => !item.available).map(item => item.id) || [])
  }, [publishedItems])

  function edit(item) {
    const existingUrl = foodPhotoUrl(item?.photo_id)
    setEditing(item?.id || 'new')
    setDraft(item ? { name: item.name, description: item.description, category: item.category,
      price_rupees: String(item.price_rupees), subscription_lunch: item.subscription_lunch } : blankItem)
    setPhotoData(undefined)
    setSavedPhotoUrl(existingUrl)
    setPhotoPreview(existingUrl)
    setError('')
  }

  function removePhoto() {
    setPhotoData(savedPhotoUrl ? null : undefined)
    setPhotoPreview('')
    setError('')
  }

  function restoreSavedPhoto() {
    setPhotoData(undefined)
    setPhotoPreview(savedPhotoUrl)
    setError('')
  }

  function chooseNewPhoto() {
    photoInputRef.current?.click()
  }

  function choosePhoto(event) {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type) || file.size > 2 * 1024 * 1024) {
      setError('Choose a JPEG, PNG or WebP photo up to 2 MB.')
      return
    }
    setReadingPhoto(true)
    const reader = new FileReader()
    reader.onload = () => {
      setPhotoPreview(reader.result)
      setPhotoData(reader.result.split(',')[1])
      setError('')
      setReadingPhoto(false)
    }
    reader.onerror = () => {
      setError('The photo could not be read. Choose it again.')
      setReadingPhoto(false)
    }
    reader.readAsDataURL(file)
  }

  async function save(event) {
    event.preventDefault()
    if (readingPhoto || busy) return
    setBusy(true)
    setError('')
    try {
      const { data: saved } = await api.post('/admin/menu/items' + (editing === 'new' ? '' : '/' + editing),
        { ...draft, price_rupees: Number(draft.price_rupees), photo_base64: photoData }, { timeout: 30000 })
      setData(current => ({ ...current, catalog: editing === 'new' ? [...current.catalog, saved] :
        current.catalog.map(item => item.id === saved.id ? saved : item) }))
      setEditing(null)
      showNotice('Food item saved.')
    } catch (err) {
      handleError(err)
    } finally {
      setBusy(false)
    }
  }

  async function publish() {
    setBusy(true)
    setError('')
    try {
      const { data: result } = await api.post('/admin/menu/publish', {
        service_date: data.service_date, menu_type: menuType, item_ids: selected, unavailable_ids: unavailable,
      })
      setData(current => ({ ...current, published: true, items: result.items }))
      showNotice(menuLabel + ' published.')
    } catch (err) {
      handleError(err)
    } finally {
      setBusy(false)
    }
  }

  if (!data || data.menu_type !== menuType || (date && data.service_date !== date)) return <main className="portal-loading"><h1>Menu Management</h1>
    <p role="status">{error || 'Loading menu editor…'}</p>{error && <button onClick={refresh}>Try again</button>}</main>

  function include(id, checked) {
    setSelected(previous => checked ? [...previous, id] : previous.filter(value => value !== id))
    if (!checked) setUnavailable(previous => previous.filter(value => value !== id))
  }

  return <div className="portal subscription-portal"><AdminSidebar admin={data.admin} />
    <main className="portal-main food-portal">
      <header className="portal-heading"><div><h1>Menu Management</h1><p>Publish subscription meals and regular dishes separately for each date.</p></div>
        <button className="action-primary" disabled={busy || readingPhoto} onClick={() => edit(null)}>Add food item</button></header>
      {editing !== null && <section><h2>{editing === 'new' ? 'Add food item' : 'Edit food item'}</h2>
        <form className="food-editor" onSubmit={save}>
          <label>Dish name<input required maxLength={100} value={draft.name} onChange={e => setDraft({ ...draft, name: e.target.value })} /></label>
          <label>Category<select value={draft.category} onChange={e => setDraft({ ...draft, category: e.target.value })}>{categories.map(value => <option key={value}>{value}</option>)}</select></label>
          <label>Price (₹)<input type="number" min={1} max={10000} required value={draft.price_rupees} onChange={e => setDraft({ ...draft, price_rupees: e.target.value })} /></label>
          <label>Description<textarea maxLength={300} value={draft.description} onChange={e => setDraft({ ...draft, description: e.target.value })} /></label>
          <div className="food-photo-editor">
            <label>Dish photo (optional)<input ref={photoInputRef} type="file" accept="image/jpeg,image/png,image/webp" disabled={busy || readingPhoto} onChange={choosePhoto} /></label>
            <small>JPEG, PNG or WebP · up to 2 MB</small>
            <DishPhotoPreview
              source={photoPreview}
              name={draft.name}
              category={draft.category}
              priceRupees={draft.price_rupees}
              subscriptionLunch={menuType === 'subscription'}
              status={photoStatus}
              busy={busy || readingPhoto}
              onReplace={chooseNewPhoto}
              onRemove={photoPreview ? removePhoto : undefined}
              onUndo={savedPhotoUrl && photoData !== undefined ? restoreSavedPhoto : undefined}
            />
          </div>
          <div className="food-editor-actions"><button type="button" className="action-outline" disabled={busy || readingPhoto} onClick={() => setEditing(null)}>Cancel</button>
            <button className="action-primary" disabled={busy || readingPhoto}>Save food item</button></div>
        </form></section>}
      <section className="food-publish"><h2>Publication settings</h2>
        <div className="food-editor">
          <label>Menu type<select value={menuType} disabled={busy || readingPhoto} onChange={e => {
            setMenuType(e.target.value); setEditing(null)
          }}>
            {Object.entries(menuLabels).map(([value, label]) => <option value={value} key={value}>{label}</option>)}
          </select></label>
          <label>Target date<input type="date" value={data.service_date} min={data.today} disabled={busy || readingPhoto} onChange={e => {
            if (e.target.value) { setDate(e.target.value); setEditing(null) }
          }} /></label>
        </div>
      </section>
      <div className="food-admin-layout"><section><h2>Food item catalog</h2>
        {!data.catalog.length ? <p>Add your first food item.</p> : <ResponsiveTable columns={['Dish', 'Category', 'Price', 'Include', 'Available', 'Action']}>{data.catalog.map(item => <tr key={item.id}><td><div className="food-catalog-dish"><FoodPhoto source={foodPhotoUrl(item.photo_id)} className="food-catalog-photo" iconSize={18} />{item.name}</div></td><td>{item.category}</td><td>{rupees(item.price_rupees)}</td>
            <td><label className="food-catalog-checkbox">
              <input aria-label={'Include ' + item.name} type="checkbox" checked={selected.includes(item.id)} disabled={busy} onChange={e => include(item.id, e.target.checked)} />
            </label></td>
            <td><label className="food-catalog-checkbox">
              <input aria-label={item.name + ' available'} type="checkbox" checked={selected.includes(item.id) && !unavailable.includes(item.id)}
                disabled={busy || !selected.includes(item.id)} onChange={e => setUnavailable(previous => e.target.checked ? previous.filter(id => id !== item.id) : [...previous, item.id])} />
            </label></td>
            <td><button className="action-outline" disabled={busy || readingPhoto} onClick={() => edit(item)}>Edit</button></td></tr>)}</ResponsiveTable>}
      </section><section className="food-publish"><h2>{menuLabel}</h2>
        <span className={'payment-status ' + (data.published ? 'paid' : 'pending')}>{data.published ? 'Published' : 'Unpublished'}</span>
        <p>{selected.length} selected · {selected.length - unavailable.length} available</p>
        <button className="action-primary" disabled={busy || !selected.length || data.service_date < data.today} onClick={publish}>
          {(data.published ? 'Republish ' : 'Publish ') + menuLabel}</button>
        {error && <p className="checkout-error">{error}</p>}
      </section></div>
    </main>
  </div>
}

export function RegularOrdersAdmin() {
  const { data, error, handleError, refresh } = usePortalData('/admin/food-orders', 'admin')
  const [selected, setSelected] = useState(null)
  const [busy, setBusy] = useState(false)
  const showNotice = useToastMessage()
  const [filter, setFilter] = useState('all')

  async function confirm() {
    setBusy(true)
    try {
      await api.post('/admin/food-orders/' + selected.id + '/confirm')
      setSelected(null)
      showNotice('Counter payment confirmed.')
      refresh()
    } catch (err) {
      handleError(err)
    } finally {
      setBusy(false)
    }
  }

  if (!data) return <main className="portal-loading"><h1>Regular food orders</h1><p role="status">{error || 'Loading food orders…'}</p>
    {error && <button onClick={refresh}>Try again</button>}</main>
  const visible = data.orders.filter(row => filter === 'all' || row.payment_status === filter)
  return <div className="portal subscription-portal"><AdminSidebar admin={data.admin} />
    <main className="portal-main food-portal"><header><h1>Regular food orders</h1><p>Review orders and confirm counter receipts after payment.</p></header>
      <section><div className="payment-heading"><h2>Regular orders</h2><label>Payment status<select value={filter} onChange={e => setFilter(e.target.value)}>
        <option value="all">All orders</option><option value="paid">Paid</option><option value="pending">Pending</option><option value="cancelled">Cancelled</option><option value="review">Requires review</option><option value="refund_pending">Refund awaiting settlement</option><option value="refunded">Refunded</option></select></label></div>
        {error && <p className="inline-error">{error}</p>}
        {visible.length ? <ResponsiveTable columns={['Reference', 'Customer', 'Items', 'Service', 'Total', 'Payment', 'Action']}>{visible.map(row => <tr key={row.id}><td>ORD-{row.id} · {formatDate(row.service_date)}</td><td>{row.customer_name}</td>
            <td>{row.lines.map(line => line.name + ' × ' + line.quantity).join(', ')}{row.instructions && <p>{row.instructions}</p>}</td>
            <td>{row.fulfillment === 'dine_in' ? 'Dine-in' : 'Takeaway'}</td>
            <td>{rupees(row.total_rupees)}</td><td>{({paid: 'Paid', pending: 'Pending', cancelled: 'Cancelled', review: 'Requires review', refund_pending: 'Refund awaiting settlement', refunded: 'Refunded'})[row.payment_status]} · {row.payment_method === 'counter' ? 'Counter' : 'Razorpay Test'}</td>
            <td>{row.payment_status === 'pending' && row.payment_method === 'counter' && row.service_date === data.today && data.ordering_open &&
              <button className="action-outline" disabled={busy} onClick={() => setSelected(row)}>Confirm receipt</button>}</td></tr>)}</ResponsiveTable> : <p>No matching orders.</p>}
        {selected && <div className="credit-reason"><h2>Confirm payment</h2><p>Confirm receipt of {rupees(selected.total_rupees)} for ORD-{selected.id}.</p>
          <button className="action-outline" disabled={busy} onClick={() => setSelected(null)}>Cancel</button>
          <button className="action-primary" disabled={busy} onClick={confirm}>Confirm received payment</button></div>}
      </section>
    </main>
  </div>
}
