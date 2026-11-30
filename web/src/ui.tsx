// Small shared pieces of the Pastel Blocks design system.
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { formatPeso, type Money } from './api'

export function Wordmark({ loading = false }: { loading?: boolean }) {
  return (
    <a href="/" className={`font-display text-[15px] ${loading ? 'is-loading' : ''}`}>
      kinsenas<span className="brand-dot">.</span>
    </a>
  )
}

export function Screen({ children, nav }: { children: ReactNode; nav?: ReactNode }) {
  return (
    <main className="mx-auto min-h-dvh max-w-xl px-[18px] pb-16 pt-5">
      <header className="flex items-center justify-between gap-3">
        <Wordmark />
        {nav}
      </header>
      {children}
    </main>
  )
}

/** Counts from the previous value to the new one in about 650ms (instant with reduced motion). */
export function CountUp({ value }: { value: number }) {
  const [shown, setShown] = useState(value)
  const from = useRef(value)
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  useEffect(() => {
    if (reduce) return
    const start = performance.now()
    const begin = from.current
    let raf = 0
    const tick = (t: number) => {
      const p = Math.min((t - start) / 650, 1)
      const v = begin + (value - begin) * (1 - Math.pow(1 - p, 3))
      from.current = v
      setShown(v)
      if (p < 1) raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [value, reduce])
  return <>{formatPeso(reduce ? value : shown)}</>
}

export function PrimaryButton(props: React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      {...props}
      className={`press w-full rounded-md bg-primary py-3 font-display text-sm text-primary-foreground disabled:opacity-50 ${props.className ?? ''}`}
    />
  )
}

export function SecondaryButton(props: React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      {...props}
      className={`press rounded-md bg-card px-4 py-2.5 font-display text-sm hover:bg-accent disabled:opacity-50 ${props.className ?? ''}`}
    />
  )
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="text-sm">{label}</span>
      {children}
      {hint && <span className="text-xs text-muted-foreground">{hint}</span>}
    </label>
  )
}

export function ErrorText({ error }: { error: string | null }) {
  if (!error) return null
  return (
    <p role="alert" className="text-sm text-destructive">
      {error}
    </p>
  )
}

/** Segmented control: the active option gets the surface pill. */
export function Segmented<T extends string>({
  options,
  value,
  onChange,
  label,
}: {
  options: { value: T; label: string }[]
  value: T
  onChange: (v: T) => void
  label: string
}) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex rounded-full bg-card/0 p-0.5">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          role="radio"
          aria-checked={o.value === value}
          onClick={() => onChange(o.value)}
          className={`press rounded-full px-3.5 py-1.5 text-sm ${o.value === value ? 'bg-card text-foreground' : 'text-muted-foreground hover:text-foreground'}`}
        >
          {o.label}
        </button>
      ))}
    </div>
  )
}

/** One line of a payslip breakdown. */
export function Line({ label, amount, strong = false, minus = false }: { label: string; amount: Money; strong?: boolean; minus?: boolean }) {
  return (
    <div className={`flex items-baseline justify-between ${strong ? 'text-foreground' : 'text-muted-foreground'}`}>
      <span className="text-sm">{label}</span>
      <span className={`tabular ${strong ? 'font-display text-base text-foreground' : 'text-sm'}`}>
        {minus && Number(amount) > 0 ? '−' : ''}
        {formatPeso(amount)}
      </span>
    </div>
  )
}

export function Breakdown({ b }: { b: { gross: Money; sss: Money; philhealth: Money; pagibig: Money; taxable: Money; withholding_tax: Money; net: Money } }) {
  return (
    <div className="flex flex-col gap-2">
      <Line label="Gross pay" amount={b.gross} strong />
      <Line label="SSS" amount={b.sss} minus />
      <Line label="PhilHealth" amount={b.philhealth} minus />
      <Line label="Pag-IBIG" amount={b.pagibig} minus />
      <Line label="Withholding tax" amount={b.withholding_tax} minus />
      <div className="my-1 h-px bg-accent" />
      <Line label="Take-home" amount={b.net} strong />
    </div>
  )
}
