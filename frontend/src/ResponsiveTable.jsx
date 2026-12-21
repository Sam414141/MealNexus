import { Children, cloneElement } from 'react'

export default function ResponsiveTable({ columns, className = '', children }) {
  const rows = Children.map(children, row => {
    const cells = Children.map(row.props.children, (cell, index) => cloneElement(cell, { role: 'cell' },
      <>
        <span aria-hidden="true" className="responsive-cell-label">{columns[index]}</span>
        <div className="responsive-cell-content">{cell.props.children}</div>
      </>))
    return cloneElement(row, { role: 'row' }, cells)
  })
  return <div className="payment-table-wrap"><table className={'payment-table responsive-table ' + className} role="table">
    <thead role="rowgroup"><tr role="row">{columns.map(column => <th key={column} scope="col" role="columnheader">{column}</th>)}</tr></thead>
    <tbody role="rowgroup">{rows}</tbody>
  </table></div>
}
