import { useState } from 'react'
import { api } from '../api/client'
import usePortalData from '../api/usePortalData'
import { useToastMessage } from '../feedback/ToastProvider'
import ResponsiveTable from '../ResponsiveTable'
import CustomerSidebar from './CustomerSidebar'
import { rupees } from './subscriptionUtils'
import './subscriptions.css'

export default function Refunds() {
  const { data, error, handleError, refresh } = usePortalData('/customer/refunds')
  const [selected, setSelected] = useState('')
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const showNotice = useToastMessage()
  const payment = data?.payments.find(item => `${item.source}:${item.reference_id}` === selected)

  async function submit(event) {
    event.preventDefault()
    if (!payment || !reason.trim() || busy) return
    setBusy(true)
    try {
      await api.post('/customer/refunds', { source: payment.source, reference_id: payment.reference_id, reason })
      showNotice('Refund review requested.')
      setSelected('')
      setReason('')
      refresh()
    } catch (err) { handleError(err) } finally { setBusy(false) }
  }

  if (!data) return <main className="portal-loading"><h1>Refund requests</h1><p role="status">{error || 'Loading refund requests…'}</p></main>
  return <div className="portal subscription-portal"><CustomerSidebar customer={data.customer} />
    <main className="portal-main"><header><h1>Refund requests</h1><p>Paid purchases require administrator review. Subscription refunds are eligible only when no credits have been used.</p></header>
      <section className="checkout-card"><h2>Request a refund review</h2>
        {data.payments.length ? <form className="admin-form" onSubmit={submit}>
          <label>Confirmed payment<select required value={selected} onChange={event => setSelected(event.target.value)} disabled={busy}>
            <option value="">Choose a payment</option>{data.payments.map(item => <option value={`${item.source}:${item.reference_id}`} key={`${item.source}:${item.reference_id}`}>{item.reference} · {item.description} · {rupees(item.amount_rupees)}</option>)}</select></label>
          <label>Reason<textarea required maxLength={500} value={reason} onChange={event => setReason(event.target.value)} disabled={busy} /></label>
          <button className="action-primary" disabled={busy || !payment || !reason.trim()}>{busy ? 'Submitting…' : 'Request review'}</button>
        </form> : <p>No additional confirmed payments available for review.</p>}
      </section>
      <section className="checkout-card"><h2>My refund requests</h2>
        {data.requests.length ? <ResponsiveTable columns={['Reference', 'Amount', 'Reason', 'Status', 'Decision']}>{data.requests.map(item => <tr key={item.id}>
          <td>{item.reference} · {item.description}</td><td>{rupees(item.amount_rupees)}</td><td>{item.reason}</td><td><span className={'payment-status ' + item.status}>{item.status === 'pending' ? 'Awaiting review' : item.status === 'approved' ? 'Approved · awaiting manual settlement' : item.status === 'refunded' ? 'Refunded' : 'Rejected'}</span></td><td>{item.decision_reason || '—'}{item.refund_reference && <small>Receipt: {item.refund_reference}</small>}</td></tr>)}</ResponsiveTable> : <p>No refund requests yet.</p>}
      </section>
    </main></div>
}
