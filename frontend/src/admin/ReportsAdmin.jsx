import { useState } from 'react'
import usePortalData from '../api/usePortalData'
import { formatDate, rupees } from '../customer/subscriptionUtils'
import { AdminShell, AdminTabs, Metric, MonthFilter, PanelHeading } from './AdminShared'

function exportReport(data) {
  const rows = [
    ['Month', data.month], ['Net Subscription Revenue', data.subscription_revenue], ['Net Regular Order Revenue', data.regular_revenue],
    ['Gross Sales Receipts', data.gross_receipts], ['Sales Refunds', data.sales_refunds], ['Unallocated Payment Refunds', data.payment_review_refunds],
    ['Net Revenue', data.total_revenue], ['Current Active Plans', data.active_plans],
    ['Current Exhausted Plans', data.exhausted_plans], ['Attended Lunches', data.attended], ['Charged Lunches', data.charged],
    [], ['Week start', 'Week end', 'Charged', 'Attended'],
    ...data.weeks.map(week => [week.start, week.end, week.charged, week.attended]),
  ]
  const file = new Blob([rows.map(row => row.join(',')).join('\r\n')], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(file)
  const link = document.createElement('a')
  link.href = url
  link.download = 'mealnexus-report-' + data.month.slice(0, 7) + '.csv'
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export default function ReportsAdmin() {
  const [month, setMonth] = useState('')
  const state = usePortalData('/admin/reports' + (month ? '?month=' + month + '-01' : ''), 'admin')
  const { data } = state
  const max = Math.max(1, ...(data?.weeks.map(week => week.charged) || []))
  return <AdminShell {...state} title="Payments, Inventory & Reports" subtitle="Review transactions, basic ingredient stock levels and operational summaries.">
    <AdminTabs />
    {data && <section><PanelHeading title="Monthly Summary Report"><div className="admin-actions">
      <MonthFilter value={month} setValue={setMonth} fallback={data.month} />
      <button className="action-primary" onClick={() => exportReport(data)}>Export Report</button>
    </div></PanelHeading>
      <div className="admin-metrics report-metrics">
        <Metric label="Net Subscription Revenue" value={rupees(data.subscription_revenue)} />
        <Metric label="Net Regular Order Revenue" value={rupees(data.regular_revenue)} />
        <Metric label="Net Revenue" value={rupees(data.total_revenue)} detail={'Gross ' + rupees(data.gross_receipts) + ' · Refunds ' + rupees(data.sales_refunds)} />
        {!!data.payment_review_refunds && <Metric label="Unallocated Payment Refunds" value={rupees(data.payment_review_refunds)} />}
        <Metric label="Active / Exhausted Plans" value={data.active_plans + ' / ' + data.exhausted_plans} detail={'Current · ' + formatDate(data.today)} />
        <Metric label="Attended / Charged Lunches" value={data.attended + ' / ' + data.charged} />
      </div>
      <div className="admin-chart"><h2>Weekly Charged vs Attended Lunches</h2>
        <p>Charged <span className="chart-key chart-charged" /> Attended <span className="chart-key chart-attended" /></p>
        {data.charged === 0 ? <p>No charged lunches in the selected month.</p> :
          <div className="chart-columns">{data.weeks.map((week, index) => <div className="chart-week" key={week.start}>
            <div className="chart-bars" aria-hidden="true"><div className="chart-charged" style={{ height: 100 * week.charged / max + '%' }} />
              <div className="chart-attended" style={{ height: 100 * week.attended / max + '%' }} /></div>
            <b>Wk {index + 1}</b><small>{week.charged} / {week.attended}</small></div>)}</div>}
      </div>
      <p>Net revenue deducts completed sales refunds in the settlement month. Subscription-funded lunches are counted through the credit ledger.</p>
    </section>}
  </AdminShell>
}
