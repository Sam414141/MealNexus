import { useState } from 'react'
import { useToastMessage } from '../feedback/ToastProvider'
import { api } from '../api/client'
import usePortalData from '../api/usePortalData'
import { rupees } from '../customer/subscriptionUtils'
import { AdminShell, AdminTabs, MonthFilter, PanelHeading, Table, Tag } from './AdminShared'

export default function CounterPayments() {
  const [month, setMonth] = useState('')
  const state = usePortalData('/admin/transactions' + (month ? '?month=' + month + '-01' : ''), 'admin')
  const { data, setError, handleError, refresh } = state
  const [filter, setFilter] = useState('all')
  const [selected, setSelected] = useState(null)
  const [busy, setBusy] = useState(false)
  const showNotice = useToastMessage()
  async function confirmPayment() {
    setBusy(true)
    setError('')
    try {
      const path = selected.kind === 'subscription_request' ? '/admin/counter-payments/' : '/admin/food-orders/'
      await api.post(path + selected.id + '/confirm')
      setSelected(null)
      showNotice('Counter payment confirmed.')
      refresh()
    } catch (err) { handleError(err) } finally { setBusy(false) }
  }
  const rows = data?.transactions.filter(item => filter === 'all' || item.status === filter) || []
  return <AdminShell {...state} title={data ? 'Payments, Inventory & Reports' : 'Counter payments'}
    subtitle="Review subscription and regular-order payments, ingredient stock levels and operational summaries.">
    <AdminTabs />
    <section><PanelHeading title="Recent Transactions"><div className="admin-actions">
      <MonthFilter value={month} setValue={value => { setSelected(null); setMonth(value) }} fallback={data?.month} />
      <label>Status<select value={filter} onChange={event => { setSelected(null); setFilter(event.target.value) }}>
        <option value="all">All transactions</option><option value="pending">Pending</option><option value="paid">Paid</option><option value="review">Requires review</option><option value="closed">Window closed</option><option value="cancelled">Cancelled</option><option value="refund_pending">Refund awaiting settlement</option><option value="refunded">Refunded</option>
      </select></label></div></PanelHeading>
      <Table columns={['Reference', 'Customer', 'Type', 'Transaction Date', 'Amount', 'Method', 'Status', 'Action']} hasRows={rows.length}>
        {rows.map(row => <tr key={row.kind + row.id}><td>{row.kind === 'subscription' ? 'SUB-' : row.kind === 'subscription_request' ? 'REQ-' : 'ORD-'}{row.id}</td><td>{row.customer_name}</td>
          <td>{row.description}</td><td>{row.confirmed_at ? new Date(row.confirmed_at).toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata' }) : '—'}</td>
          <td>{rupees(row.amount)}</td><td>{row.payment_method === 'counter' ? 'Counter' : 'Razorpay Test'}</td>
          <td><Tag tone={row.status}>{({closed: 'Window closed', paid: 'Paid', review: 'Requires review', pending: 'Pending', cancelled: 'Cancelled', refund_pending: 'Refund awaiting settlement', refunded: 'Refunded'})[row.status]}</Tag></td>
          <td>{row.can_confirm && <button disabled={busy} onClick={() => setSelected(row)}>Confirm payment</button>}</td></tr>)}</Table>
      <p>Pending transactions are listed by service start month. Confirm receipts after payment at the mess counter.</p>
      {selected && <div className="payment-confirm" role="group" aria-label="Confirm counter payment">
        <b>Confirm receipt of {rupees(selected.amount)} for {selected.customer_name}?</b>
        <div className="admin-actions"><button disabled={busy} onClick={() => setSelected(null)}>Cancel</button>
          <button className="action-primary" disabled={busy} onClick={confirmPayment}>{busy ? 'Confirming…' : 'Confirm receipt'}</button></div></div>}
    </section>
  </AdminShell>
}
