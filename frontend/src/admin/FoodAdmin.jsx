import { useEffect, useState } from 'react'
import { CalendarDays, CreditCard, LayoutDashboard, ShoppingBag, Utensils } from 'lucide-react'
import { NavLink, useNavigate } from 'react-router-dom'
import { api, authError } from '../api/client'
import usePortalData from '../api/usePortalData'
import { formatDate, rupees } from '../customer/subscriptionUtils'
import brand from '../customer/icons/brand.svg'
import '../customer/customer.css'
import '../customer/subscriptions.css'
import '../customer/food.css'

const categories = ['Thali', 'Curry', 'Dal & Rice', 'Breads & Sides', 'Beverage']
const blankItem = { name: '', description: '', category: 'Thali', price_rupees: '', subscription_lunch: false }

function AdminFoodSidebar({ admin }) {
  const navigate = useNavigate()
  const [error, setError] = useState('')
  async function signOut() {
    try {
      await api.post('/auth/signout')
      navigate('/signin', { replace: true })
    } catch (err) {
      setError(authError(err))
    }
  }
  return <aside className="portal-sidebar"><div className="portal-brand">
    <span><img src={brand} width="20" height="20" alt="" /></span><div>MealNexus<small>Admin Console</small></div></div>
    <nav aria-label="Administrator navigation"><NavLink to="/admin/dashboard"><LayoutDashboard size={20} />Overview</NavLink>
      <NavLink to="/admin/menu"><Utensils size={20} />Daily Menu Editor</NavLink>
      <NavLink to="/admin/scheduling"><CalendarDays size={20} />Scheduling &amp; Credits</NavLink>
      <NavLink to="/admin/orders"><ShoppingBag size={20} />Regular food orders</NavLink>
      <NavLink to="/admin/payments"><CreditCard size={20} />Payments &amp; Reports</NavLink></nav>
    <div className="portal-identity payment-identity">{admin.full_name}<button onClick={signOut}>Sign out</button>{error && <p role="alert">{error}</p>}</div>
  </aside>
}

export function MenuAdmin() {
  const [date, setDate] = useState('')
  const { data, setData, error, setError, handleError, refresh } = usePortalData('/admin/menu' + (date ? '?service_date=' + date : ''), 'admin')
  const [selected, setSelected] = useState([])
  const [unavailable, setUnavailable] = useState([])
  const [editing, setEditing] = useState(null)
  const [draft, setDraft] = useState(blankItem)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const serviceDate = data?.service_date || date

  useEffect(() => {
    if (data) {
      setSelected(data.items.map(item => item.id))
      setUnavailable(data.items.filter(item => !item.available).map(item => item.id))
    }
  }, [serviceDate, data?.published])

  function edit(item) {
    setEditing(item?.id || 'new')
    setDraft(item ? { name: item.name, description: item.description, category: item.category,
      price_rupees: String(item.price_rupees), subscription_lunch: item.subscription_lunch } : blankItem)
    setNotice('')
    setError('')
  }

  async function save(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const { data: saved } = await api.post('/admin/menu/items' + (editing === 'new' ? '' : '/' + editing),
        { ...draft, price_rupees: Number(draft.price_rupees) })
      setData(current => ({ ...current, catalog: editing === 'new' ? [...current.catalog, saved] :
        current.catalog.map(item => item.id === saved.id ? saved : item) }))
      setEditing(null)
      setNotice('Food item saved.')
    } catch (err) {
      handleError(err)
    } finally {
      setBusy(false)
    }
  }

  async function publish() {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const { data: result } = await api.post('/admin/menu/publish', {
        service_date: data.service_date, item_ids: selected, unavailable_ids: unavailable,
      })
      setData(current => ({ ...current, published: true, items: result.items }))
      setNotice('Daily menu published.')
    } catch (err) {
      handleError(err)
    } finally {
      setBusy(false)
    }
  }

  if (!data) return <main className="portal-loading"><h1>Menu &amp; Daily Menu Management</h1>
    <p role="status">{error || 'Loading menu editor…'}</p>{error && <button onClick={refresh}>Try again</button>}</main>

  function include(id, checked) {
    setSelected(previous => checked ? [...previous, id] : previous.filter(value => value !== id))
    if (!checked) setUnavailable(previous => previous.filter(value => value !== id))
  }

  return <div className="portal subscription-portal"><AdminFoodSidebar admin={data.admin} />
    <main className="portal-main food-portal">
      <header className="portal-heading"><div><h1>Menu &amp; Daily Menu Management</h1><p>Manage food catalog items and publish dated lunch menus.</p></div>
        <button className="action-primary" disabled={busy} onClick={() => edit(null)}>Add food item</button></header>
      {editing !== null && <section><h2>{editing === 'new' ? 'Add food item' : 'Edit food item'}</h2>
        <form className="food-editor" onSubmit={save}>
          <label>Dish name<input required maxLength={100} value={draft.name} onChange={e => setDraft({ ...draft, name: e.target.value })} /></label>
          <label>Category<select value={draft.category} onChange={e => setDraft({ ...draft, category: e.target.value })}>{categories.map(value => <option key={value}>{value}</option>)}</select></label>
          <label>Price (₹)<input type="number" min={1} max={10000} required value={draft.price_rupees} onChange={e => setDraft({ ...draft, price_rupees: e.target.value })} /></label>
          <label>Description<textarea maxLength={300} value={draft.description} onChange={e => setDraft({ ...draft, description: e.target.value })} /></label>
          <label className="food-checkbox"><input type="checkbox" checked={draft.subscription_lunch} onChange={e => setDraft({ ...draft, subscription_lunch: e.target.checked })} />Subscription lunch item</label>
          <div className="food-editor-actions"><button type="button" className="action-outline" disabled={busy} onClick={() => setEditing(null)}>Cancel</button>
            <button className="action-primary" disabled={busy}>Save food item</button></div>
        </form></section>}
      <div className="food-admin-layout"><section><h2>Food item catalog</h2>
        {!data.catalog.length ? <p>Add your first food item.</p> : <div className="payment-table-wrap"><table className="payment-table">
          <thead><tr><th>Dish</th><th>Category</th><th>Price</th><th>Include</th><th>Available</th><th>Action</th></tr></thead>
          <tbody>{data.catalog.map(item => <tr key={item.id}><td>{item.name}</td><td>{item.category}</td><td>{rupees(item.price_rupees)}</td>
            <td><input aria-label={'Include ' + item.name} type="checkbox" checked={selected.includes(item.id)} disabled={busy} onChange={e => include(item.id, e.target.checked)} /></td>
            <td><input aria-label={item.name + ' available'} type="checkbox" checked={selected.includes(item.id) && !unavailable.includes(item.id)}
              disabled={busy || !selected.includes(item.id)} onChange={e => setUnavailable(previous => e.target.checked ? previous.filter(id => id !== item.id) : [...previous, item.id])} /></td>
            <td><button className="action-outline" disabled={busy} onClick={() => edit(item)}>Edit</button></td></tr>)}</tbody></table></div>}
      </section><section className="food-publish"><h2>Daily menu preview</h2>
        <span className={'payment-status ' + (data.published ? 'paid' : 'pending')}>{data.published ? 'Published' : 'Unpublished'}</span>
        <label>Target date<input type="date" value={data.service_date} min={data.today} disabled={busy} onChange={e => {
          if (e.target.value) { setDate(e.target.value); setNotice(''); setEditing(null) }
        }} /></label>
        <p>{selected.length} selected · {selected.length - unavailable.length} available</p>
        <button className="action-primary" disabled={busy || !selected.length || data.service_date < data.today} onClick={publish}>
          {data.published ? 'Update / Republish Daily Menu' : 'Publish Daily Menu'}</button>
        {notice && <p role="status">{notice}</p>}{error && <p role="alert" className="checkout-error">{error}</p>}
      </section></div>
    </main>
  </div>
}

export function RegularOrdersAdmin() {
  const { data, error, handleError, refresh } = usePortalData('/admin/food-orders', 'admin')
  const [selected, setSelected] = useState(null)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [filter, setFilter] = useState('all')

  async function confirm() {
    setBusy(true)
    try {
      await api.post('/admin/food-orders/' + selected.id + '/confirm')
      setSelected(null)
      setNotice('Counter payment confirmed.')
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
  return <div className="portal subscription-portal"><AdminFoodSidebar admin={data.admin} />
    <main className="portal-main food-portal"><header><h1>Regular food orders</h1><p>Review orders and confirm counter receipts after payment.</p></header>
      <section><div className="payment-heading"><h2>Regular orders</h2><label>Payment status<select value={filter} onChange={e => setFilter(e.target.value)}>
        <option value="all">All orders</option><option value="paid">Paid</option><option value="pending">Pending</option></select></label></div>
        {notice && <p role="status">{notice}</p>}{error && <p role="alert">{error}</p>}
        {visible.length ? <div className="payment-table-wrap"><table className="payment-table"><thead><tr><th>Reference</th><th>Customer</th><th>Items</th><th>Service</th><th>Total</th><th>Payment</th><th>Action</th></tr></thead>
          <tbody>{visible.map(row => <tr key={row.id}><td>ORD-{row.id} · {formatDate(row.service_date)}</td><td>{row.customer_name}</td>
            <td>{row.lines.map(line => line.name + ' × ' + line.quantity).join(', ')}{row.instructions && <p>{row.instructions}</p>}</td>
            <td>{row.fulfillment === 'dine_in' ? 'Dine-in' : 'Takeaway'}</td>
            <td>{rupees(row.total_rupees)}</td><td>{row.payment_status === 'paid' ? 'Paid' : 'Pending'} · {row.payment_method === 'counter' ? 'Counter' : 'Razorpay Test'}</td>
            <td>{row.payment_status === 'pending' && row.payment_method === 'counter' && row.service_date === data.today &&
              <button className="action-outline" disabled={busy} onClick={() => setSelected(row)}>Confirm receipt</button>}</td></tr>)}</tbody></table></div> : <p>No matching orders.</p>}
        {selected && <div className="credit-reason"><h2>Confirm payment</h2><p>Confirm receipt of {rupees(selected.total_rupees)} for ORD-{selected.id}.</p>
          <button className="action-outline" disabled={busy} onClick={() => setSelected(null)}>Cancel</button>
          <button className="action-primary" disabled={busy} onClick={confirm}>Confirm received payment</button></div>}
      </section>
    </main>
  </div>
}
