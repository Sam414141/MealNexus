import { useState } from 'react'
import { api } from '../api/client'
import usePortalData from '../api/usePortalData'
import { useToastMessage } from '../feedback/ToastProvider'
import { AdminShell, AdminTabs, Table, Tag } from './AdminShared'
import { rupees } from '../customer/subscriptionUtils'

export default function RefundsAdmin() {
  const state = usePortalData('/admin/refunds', 'admin')
  const [selected, setSelected] = useState(null)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const notice = useToastMessage()

  function selectAction(item, action) {
    setSelected({ item, action })
    setReason('')
  }

  async function submit(event) {
    event.preventDefault()
    if (!selected || !reason.trim() || busy) return
    setBusy(true)
    try {
      const { item, action } = selected
      const settlement = action === 'settle'
      await api.post(`/admin/refunds/${item.id}/${settlement ? 'settle' : 'review'}`,
        settlement ? { reference: reason.trim() } : { decision: action, reason: reason.trim() }, { timeout: 30000 })
      notice(settlement ? 'Manual refund recorded.' : action === 'approved' ? 'Refund approved.' : 'Refund request rejected.')
      setSelected(null)
      state.refresh()
    } catch (err) { state.handleError(err) } finally { setBusy(false) }
  }

  return <AdminShell {...state} title="Refund requests" subtitle="Review exceptional refunds and record completed manual settlements.">
    <AdminTabs />
    {selected && <section><h2>{selected.action === 'settle' ? 'Record manual refund' : selected.action === 'approved' ? 'Approve refund' : 'Reject refund'}</h2>
      <p>{selected.item.reference} · {rupees(selected.item.amount_rupees)}</p>
      <form className="admin-form" onSubmit={submit}>
        {selected.action === 'settle' ? <>
          <p>{selected.item.payment_method === 'razorpay' ? 'Process the refund manually in Razorpay Test Mode and enter the processed refund ID.' : 'Return the full amount at the mess counter, then enter its receipt reference.'}</p>
          <label>{selected.item.payment_method === 'razorpay' ? 'Razorpay test refund ID' : 'Refund receipt reference'}<input required maxLength={96} value={reason} disabled={busy} onChange={event => setReason(event.target.value)} /></label>
        </> : <>
          {selected.action === 'approved' && <p>Approval suspends any remaining meal or order fulfillment until the manual refund is recorded.</p>}
          <label>Decision reason<textarea required maxLength={500} value={reason} disabled={busy} onChange={event => setReason(event.target.value)} /></label>
        </>}
        <div className="admin-actions"><button type="button" disabled={busy} onClick={() => setSelected(null)}>Cancel</button>
          <button className="action-primary" disabled={busy || !reason.trim()}>{busy ? 'Saving…' : selected.action === 'settle' ? 'Record completed refund' : selected.action === 'approved' ? 'Confirm approval' : 'Confirm rejection'}</button></div>
      </form>
    </section>}
    <section><h2>Customer refund requests</h2>
      <Table columns={['Reference', 'Customer', 'Amount', 'Reason', 'Status', 'Decision', 'Action']} hasRows={state.data?.requests.length}>
        {state.data?.requests.map(item => <tr key={item.id}><td>{item.reference} · {item.description}</td><td>{item.customer_name}</td>
          <td>{rupees(item.amount_rupees)} · {item.payment_method === 'razorpay' ? 'Razorpay Test' : 'Counter'}</td><td>{item.reason}</td>
          <td><Tag tone={item.status}>{item.status === 'pending' ? 'Awaiting review' : item.status === 'approved' ? 'Awaiting settlement' : item.status === 'refunded' ? 'Refunded' : 'Rejected'}</Tag></td>
          <td>{item.decision_reason || '—'}{item.refund_reference && <small>Receipt: {item.refund_reference}</small>}</td>
          <td>{item.status === 'pending' && <>{item.can_approve ? <button disabled={busy} onClick={() => selectAction(item, 'approved')}>Approve</button> : <small>Ineligible for approval</small>}
            <button disabled={busy} onClick={() => selectAction(item, 'rejected')}>Reject</button></>}
            {item.status === 'approved' && <button disabled={busy} onClick={() => selectAction(item, 'settle')}>Record refund</button>}</td></tr>)}
      </Table>
    </section>
  </AdminShell>
}
