import { Link, NavLink } from 'react-router-dom'
import AdminSidebar from './AdminSidebar'

export function AdminShell({ data, title, subtitle, error, refresh, children, action }) {
  if (!data) return <main className="portal-loading"><h1>{title}</h1>
    <p role="status">{error || 'Checking administrator access…'}</p>{error && <button onClick={refresh}>Try again</button>}</main>
  return <div className="portal subscription-portal admin-console"><AdminSidebar admin={data.admin} />
    <main className="portal-main">
      <header className="admin-heading"><div><h1>{title}</h1><p>{subtitle}</p></div>{action}</header>
      {error && <p role="alert" className="admin-error">{error}</p>}{children}
    </main></div>
}

export function AdminTabs() {
  return <nav className="admin-tabs" aria-label="Payments, inventory and reports">
    {[['payments', 'Payments'], ['inventory', 'Inventory'], ['reports', 'Reports']].map(([path, label]) =>
      <NavLink key={path} to={'/admin/' + path}>{label}</NavLink>)}
  </nav>
}

export function Table({ columns, children, empty, hasRows }) {
  return hasRows ? <div className="payment-table-wrap"><table className="payment-table admin-table">
    <thead><tr>{columns.map(column => <th key={column} scope="col">{column}</th>)}</tr></thead>
    <tbody>{children}</tbody></table></div> : <p>{empty || 'No records to display.'}</p>
}

export function Tag({ tone, children }) {
  return <span className={'payment-status ' + tone}>{children}</span>
}

export function Metric({ label, value, detail }) {
  return <div className="admin-metric"><span>{label}</span><strong>{value}</strong>{detail && <small>{detail}</small>}</div>
}

export function PanelHeading({ title, link, children }) {
  return <div className="payment-heading"><h2>{title}</h2>{link ? <Link to={link[0]}>{link[1]}</Link> : children}</div>
}

export function MonthFilter({ value, setValue, fallback }) {
  return <label>Month <input type="month" value={value || fallback?.slice(0, 7) || ''} max="9998-12"
    onChange={event => setValue(event.target.value)} /></label>
}
