export function downloadText(filename: string, text: string, type: string): void {
  const url = URL.createObjectURL(new Blob([text], { type }))
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}

/** A leading =, +, - or @ would be run as a formula by a spreadsheet. */
function cell(value: unknown): string {
  const text = String(value ?? '')
  const safe = /^[=+\-@\t\r]/.test(text) ? `'${text}` : text
  return `"${safe.replace(/"/g, '""')}"`
}

export function downloadCsv(filename: string, rows: unknown[][]): void {
  downloadText(filename, rows.map(row => row.map(cell).join(',')).join('\r\n'), 'text/csv')
}
