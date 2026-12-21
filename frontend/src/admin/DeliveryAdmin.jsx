import { useState } from 'react'
import { useToastMessage } from '../feedback/ToastProvider'
import { api } from '../api/client'
import usePortalData from '../api/usePortalData'
import { AdminShell, Table, Tag } from './AdminShared'

function DeliverySettings({ data, setData, setError, handleError, refresh }) {
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const showNotice = useToastMessage()

  async function save(pincode, enabled) {
    setBusy(true)
    setError('')
    try {
      const { data: result } = await api.post('/admin/delivery-pincodes', { pincode, enabled })
      setData(result)
      setCode('')
      showNotice(`${pincode} ${enabled ? 'enabled' : 'disabled'} for new delivery selections.`)
    } catch (err) { handleError(err) } finally { setBusy(false) }
  }

  return <>
    <section><h2>Enable a delivery PIN code</h2>
      <p>Tiffin delivery is free for the demo. Each lunch uses one subscription credit.</p>
      <form className="admin-form" onSubmit={event => { event.preventDefault(); save(code, true) }}>
        <label>Six-digit PIN code<input value={code} onChange={event => setCode(event.target.value)} inputMode="numeric"
          pattern="[1-9][0-9]{5}" maxLength={6} required disabled={busy} /></label>
        <button className="action-primary" disabled={busy || !/^[1-9][0-9]{5}$/.test(code)}>Enable PIN code</button>
      </form>
    </section>
    <section><div className="admin-heading"><h2>Delivery PIN codes</h2><button type="button" disabled={busy} onClick={refresh}>Refresh</button></div>
      <p>Disabling a PIN code prevents new tiffin selections and unpaid checkout confirmations. Confirmed subscription defaults and saved meal selections retain their recorded delivery addresses.</p>
      <Table columns={['PIN code', 'Eligibility', 'Action']} hasRows={data.pincodes.length > 0} empty="No delivery PIN codes have been enabled yet.">
        {data.pincodes.map(row => <tr key={row.pincode}><td>{row.pincode}</td>
          <td><Tag tone={row.enabled ? 'active' : 'closed'}>{row.enabled ? 'Enabled' : 'Disabled'}</Tag></td>
          <td><button type="button" disabled={busy} onClick={() => save(row.pincode, !row.enabled)}>{row.enabled ? 'Disable' : 'Enable'} {row.pincode}</button></td></tr>)}
      </Table>
    </section>
  </>
}

export default function DeliveryAdmin() {
  const state = usePortalData('/admin/delivery-pincodes', 'admin')
  return <AdminShell {...state} title="Tiffin Delivery Settings" subtitle="Manage eligible PIN codes for subscription meal delivery.">
    {state.data && <DeliverySettings {...state} />}
  </AdminShell>
}
