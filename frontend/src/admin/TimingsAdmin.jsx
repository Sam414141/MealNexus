import { useState } from 'react'
import { api } from '../api/client'
import usePortalData from '../api/usePortalData'
import { AdminShell, Tag } from './AdminShared'

function cutoff(start) {
  const [hours, minutes] = start.split(':').map(Number)
  return String((hours + 20) % 24).padStart(2, '0') + ':' + String(minutes).padStart(2, '0')
}

function ProposedSchedule({ data, refresh, handleError, setError }) {
  const [start, setStart] = useState(data.starts_at || data.active_start)
  const [end, setEnd] = useState(data.ends_at || '')
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  async function save(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await api.post('/admin/timings', { starts_at: start, ends_at: end })
      setNotice('Proposal saved. Current service and cutoff times remain in effect.')
    } catch (err) { handleError(err) } finally { setBusy(false) }
  }
  return <>
    <div className="admin-heading"><Tag tone="pending">Policy under review · demo configuration</Tag>
      <button onClick={refresh} type="button">Refresh proposal</button></div>
    {notice && <p role="status">{notice}</p>}
    <div className="admin-grid">
      <section><h2>Proposed Service Schedule</h2>
        <form className="admin-form" onSubmit={save}>
          <label className="admin-wide">Meal type<input value="Lunch (Subscription & Regular)" readOnly /></label>
          <label>Service Start (IST)<input type="time" value={start} onChange={event => setStart(event.target.value)} required /></label>
          <label>Service End (IST)<input type="time" value={end} onChange={event => setEnd(event.target.value)} required /></label>
          <button className="action-primary admin-wide" disabled={busy || !start || !end || end <= start}>{busy ? 'Saving…' : 'Save Proposed Schedule'}</button>
        </form>
      </section>
      <section><h2>Cutoff & Impact Preview</h2>
        <dl className="admin-preview">
          <div><dt>Calculated 4-hour cutoff</dt><dd>{start ? cutoff(start) + ' IST' + (start < '04:00' ? ' (previous day)' : '') : '—'}</dd></div>
          <div><dt>Existing future lunches</dt><dd>{data.future_bookings} bookings</dd></div>
          <div><dt>Current demo service start</dt><dd>{data.active_start} IST</dd></div>
        </dl>
        <p>Saved proposals await policy approval. Existing booking cutoffs and the demo worker use the current configuration.</p>
      </section>
    </div>
  </>
}

export default function TimingsAdmin() {
  const state = usePortalData('/admin/timings', 'admin')
  return <AdminShell {...state} title="Meal Service Timing Settings" subtitle="Propose lunch service timings and preview the cutoff.">
    {state.data && <ProposedSchedule {...state} />}
  </AdminShell>
}
