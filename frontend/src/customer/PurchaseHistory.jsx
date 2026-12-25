import { useRef, useState } from 'react'
import { api, authError } from '../api/client'
import usePortalData from '../api/usePortalData'
import { useToastMessage } from '../feedback/ToastProvider'
import ResponsiveTable from '../ResponsiveTable'
import CustomerSidebar from './CustomerSidebar'
import { formatDate, rupees, statusLabels } from './subscriptionUtils'
import './subscriptions.css'

const paymentLabels = {
  ...statusLabels, paid: 'Paid', pending: 'Pending payment',
  cancelled: 'Cancelled', review: 'Payment requires review',
}
const refundLabels = {
  pending: 'Awaiting admin review', approved: 'Approved · awaiting settlement',
  rejected: 'Rejected', refunded: 'Refunded',
}

export default function PurchaseHistory() {
  const { data, setData, error, handleError, refresh } = usePortalData('/customer/purchase-history')
  const [purchase, setPurchase] = useState(null)
  const [reason, setReason] = useState('')
  const [submissionError, setSubmissionError] = useState('')
  const [busy, setBusy] = useState(false)
  const dialog = useRef(null)
  const heading = useRef(null)
  const showNotice = useToastMessage()

  function openRefund(item) {
    setPurchase(item)
    setReason('')
    setSubmissionError('')
    dialog.current.showModal()
  }

  async function submit(event) {
    event.preventDefault()
    if (!purchase || !reason.trim() || busy) return
    setBusy(true)
    setSubmissionError('')
    const { source, reference_id } = purchase
    try {
      const { data: refund } = await api.post('/customer/refunds', { source, reference_id, reason: reason.trim() })
      setData(current => ({ ...current, purchases: current.purchases.map(item => (
        item.source === source && item.reference_id === reference_id
          ? { ...item, refund, can_request_refund: false }
          : item
      )) }))
      dialog.current.close()
      heading.current.focus()
      showNotice('Refund request submitted for admin review.')
    } catch (err) {
      if ([401, 403].includes(err.response?.status)) handleError(err)
      else setSubmissionError(authError(err))
    } finally { setBusy(false) }
  }

  if (!data) return <main className="portal-loading"><h1>Purchase History</h1>
    <p role="status">{error || 'Loading purchases…'}</p>
    {error && <button type="button" className="action-outline" onClick={refresh}>Try again</button>}
  </main>

  return <div className="portal subscription-portal"><CustomerSidebar customer={data.customer} />
    <main className="portal-main">
      <header><h1 ref={heading} tabIndex={-1}>Purchase History</h1>
        <p>Track food orders, subscription payments and refund decisions.</p></header>
      <section className="checkout-card purchase-history">
        {data.purchases.length ? <ResponsiveTable columns={['Purchase', 'Date', 'Amount', 'Payment', 'Refund']}>
          {data.purchases.map(item => <tr key={`${item.source}:${item.reference_id}`}>
            <td>{item.description}<small>{item.reference}</small></td>
            <td>{formatDate(item.date)}
              {['pending_payment', 'payment_window_closed'].includes(item.payment_status) && <small>Requested plan start</small>}</td>
            <td>{rupees(item.amount_rupees)}<small>{item.payment_method === 'razorpay' ? 'Razorpay' : 'Mess counter'}</small></td>
            <td><span className={'payment-status ' + item.payment_status}>{paymentLabels[item.payment_status]}</span>
              {item.plan_status && <small>{statusLabels[item.plan_status]}</small>}</td>
            <td>{item.refund ? <>
              <span className={'payment-status ' + item.refund.status}>{refundLabels[item.refund.status]}</span>
              <small>Request: {item.refund.reason}</small>
              {item.refund.decision_reason && <small>Admin decision: {item.refund.decision_reason}</small>}
              {item.refund.refund_reference && <small>Receipt: {item.refund.refund_reference}</small>}
            </> : item.can_request_refund ? <button type="button" className="action-outline"
              aria-label={`Request refund for ${item.reference}`} onClick={() => openRefund(item)}>Request refund</button> : '—'}</td>
          </tr>)}
        </ResponsiveTable> : <p>No purchases yet.</p>}
      </section>
      <dialog ref={dialog} className="checkout-card purchase-refund-dialog" aria-labelledby="purchase-refund-title"
        onCancel={event => { if (busy) event.preventDefault() }}>
        <h2 id="purchase-refund-title">Request a refund</h2>
        {purchase && <p>{purchase.description} · {purchase.reference} · {rupees(purchase.amount_rupees)}</p>}
        <form onSubmit={submit}>
          <label>Reason<textarea required maxLength={500} rows={4} value={reason}
            onChange={event => setReason(event.target.value)} disabled={busy} /></label>
          {submissionError && <p className="checkout-error" role="alert">{submissionError}</p>}
          <div className="purchase-refund-actions">
            <button type="button" className="action-outline" disabled={busy} onClick={() => dialog.current.close()}>Cancel</button>
            <button className="action-primary" disabled={busy || !reason.trim()}>{busy ? 'Submitting…' : 'Send request'}</button>
          </div>
        </form>
      </dialog>
    </main></div>
}
