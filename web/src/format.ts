// Date and period labels for display.

export function formatDate(iso: string): string {
  return new Date(`${iso}T00:00:00`).toLocaleDateString('en-PH', { month: 'short', day: 'numeric', year: 'numeric' })
}

export function periodLabel(run: { period_start: string; period_end: string }): string {
  const s = new Date(`${run.period_start}T00:00:00`)
  const e = new Date(`${run.period_end}T00:00:00`)
  const month = s.toLocaleDateString('en-PH', { month: 'short' })
  return `${month} ${s.getDate()} to ${e.getDate()}, ${s.getFullYear()}`
}
