import type { ReactNode } from "react";

interface Column {
  label: string;
  /** Hidden on narrow screens. The first column always stays. */
  wide?: boolean;
  numeric?: boolean;
}

interface TableProps<T> {
  caption: string;
  columns: Column[];
  rows: T[];
  rowKey: (row: T) => string;
  cells: (row: T) => ReactNode[];
}

export function Table<T>({ caption, columns, rows, rowKey, cells }: TableProps<T>) {
  const style = (column: Column | undefined) =>
    `px-4 first:pl-5 last:pr-5 ${column?.wide ? "hidden md:table-cell" : ""} ${
      column?.numeric ? "text-right tabular-nums" : ""
    }`;
  return (
    <div className="overflow-x-auto rounded-lg border border-line bg-surface">
      <table className="w-full text-left">
        <caption className="sr-only">{caption}</caption>
        <thead className="border-b border-line text-sm text-muted">
          <tr>
            {columns.map((column) => (
              <th key={column.label} scope="col" className={`py-3 font-medium ${style(column)}`}>
                {column.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {rows.map((row) => (
            <tr key={rowKey(row)}>
              {cells(row).map((cell, index) => (
                <td key={columns[index]?.label} className={`py-3 align-top ${style(columns[index])}`}>
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
