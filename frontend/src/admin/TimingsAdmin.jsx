import { useState } from 'react'
import { useToastMessage } from '../feedback/ToastProvider'
import { api } from '../api/client'
import usePortalData from '../api/usePortalData'
import { AdminShell, Tag } from './AdminShared'
import { formatDate } from '../customer/subscriptionUtils'

function cutoff(start, hoursBefore) {
  const [hours, minutes] = start.split(':').map(Number)
  return String((hours + 24 - hoursBefore) % 24).padStart(2, '0') + ':' + String(minutes).padStart(2, '0')
}

function ScheduleSettings({ data, setData, refresh, handleError, setError }) {
  const [start, setStart] = useState(data.active_start)
  const [end, setEnd] = useState(data.active_end)
  const [effectiveOn, setEffectiveOn] = useState(data.earliest_effective_on)
  const [busy, setBusy] = useState(false)
  const showNotice = useToastMessage()
  async function save(event) {
    event.preventDefault()
    const schedule = Object.fromEntries(new FormData(event.currentTarget))
    setBusy(true)
    setError('')
    try {
      const result = await api.post('/admin/timings', schedule)
      setData(result.data)
      showNotice('Lunch timings scheduled from ' + formatDate(schedule.effective_on) + '.')
    } catch (err) { handleError(err) } finally { setBusy(false) }
  }
  return <>
    <div className="admin-heading"><Tag tone="paid">Current lunch: {data.active_start} – {data.active_end} IST</Tag>
      <button onClick={refresh} type="button">Refresh schedule</button></div>
    <div className="admin-grid">
      <section><h2>Schedule Service Timings</h2>
        <form className="admin-form" onSubmit={save}>
          <label className="admin-wide">Meal type<input value="Lunch (Subscription & Regular)" readOnly /></label>
          <label className="admin-wide">Effective Date<input name="effective_on" type="date" min={data.earliest_effective_on} value={effectiveOn} onInput={event => setEffectiveOn(event.currentTarget.value)} required /></label>
          <label>Service Start (IST)<input name="starts_at" type="time" min="03:00" value={start} onInput={event => setStart(event.currentTarget.value)} required /></label>
          <label>Service End (IST)<input name="ends_at" type="time" value={end} onInput={event => setEnd(event.currentTarget.value)} required /></label>
          <button className="action-primary admin-wide" disabled={busy || !effectiveOn || effectiveOn < data.earliest_effective_on || !start || !end || start < '03:00' || end <= start}>{busy ? 'Saving…' : 'Schedule timings'}</button>
        </form>
      </section>
      <section><h2>Cutoff & Impact Preview</h2>
        <dl className="admin-preview">
          <div><dt>Calculated {data.cutoff_hours}-hour cutoff</dt><dd>{start ? cutoff(start, data.cutoff_hours) + ' IST' : '—'}</dd></div>
          <div><dt>Existing future lunches</dt><dd>{data.future_bookings} bookings</dd></div>
          <div><dt>Current cancellation cutoff</dt><dd>{data.cutoff} IST</dd></div>
        </dl>
        <p>Timing changes start on the selected future date. Affected open bookings follow the new schedule. Skips preserve credits through the cutoff.</p>
      </section>
    </div>
    <section><h2>Upcoming timing changes</h2>
      {data.scheduled.length === 0 ? <p>No upcoming changes.</p> : <ul className="subscription-list">
        {data.scheduled.map(row => <li key={row.effective_on}>
          <div><b>{formatDate(row.effective_on)}</b><p>{row.starts_at} – {row.ends_at} IST · Cutoff {cutoff(row.starts_at, data.cutoff_hours)} IST</p></div>
          <button type="button" disabled={busy} onClick={() => { setEffectiveOn(row.effective_on); setStart(row.starts_at); setEnd(row.ends_at) }}>Edit</button>
        </li>)}
      </ul>}
    </section>
  </>
}

export default function TimingsAdmin() {
  const state = usePortalData('/admin/timings', 'admin')
  return <AdminShell {...state} title="Meal Service Timing Settings" subtitle="Schedule future lunch service timings and preview the cancellation cutoff.">
    {state.data && <ScheduleSettings {...state} />}
  </AdminShell>
}
