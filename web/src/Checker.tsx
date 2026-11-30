// US1: public take-home checker. Results update as you type; no button needed.
import { Wallet } from '@phosphor-icons/react'
import { useEffect, useState } from 'react'
import { api, ApiError, type Breakdown as Result } from './api'
import { Breakdown, CountUp, ErrorText, Field, PrimaryButton, Screen, Segmented } from './ui'

const WORK_WEEKS = [
  { days: 313, label: '6 days a week' },
  { days: 261, label: '5 days a week' },
  { days: 395, label: 'Every day, incl. rest days' },
]

export default function Checker({ go }: { go: (path: string) => void }) {
  const [payType, setPayType] = useState<'monthly' | 'daily'>('monthly')
  const [salary, setSalary] = useState('25000')
  const [dailyRate, setDailyRate] = useState('600')
  const [days, setDays] = useState('22')
  const [emrDays, setEmrDays] = useState(313)
  const [isMwe, setIsMwe] = useState(false)
  const [result, setResult] = useState<Result | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const body =
      payType === 'monthly'
        ? { monthly_salary: salary, is_mwe: isMwe }
        : { daily_rate: dailyRate, days_worked: days, emr_days: emrDays, is_mwe: isMwe }
    const controller = new AbortController()
    const t = setTimeout(async () => {
      try {
        const r = await api<Result>('POST', '/checker/take-home', body)
        if (!controller.signal.aborted) {
          setResult(r)
          setError(null)
        }
      } catch (e) {
        if (!controller.signal.aborted) setError(e instanceof ApiError ? friendly(e) : 'Could not reach the server.')
      }
    }, 250)
    return () => {
      controller.abort()
      clearTimeout(t)
    }
  }, [payType, salary, dailyRate, days, emrDays, isMwe])

  return (
    <Screen
      nav={
        <a href="/login" onClick={(e) => (e.preventDefault(), go('/login'))} className="text-sm text-muted-foreground underline-offset-[3px] hover:text-foreground hover:underline">
          Log in
        </a>
      }
    >
      <h1 className="mt-8 text-2xl">How much do you take home?</h1>
      <p className="text-sm text-muted-foreground">SSS, PhilHealth, Pag-IBIG and tax, from the official tables in force today.</p>

      <section className="mt-6 flex flex-col gap-4">
        <Segmented
          label="How are you paid?"
          value={payType}
          onChange={setPayType}
          options={[
            { value: 'monthly', label: 'Monthly salary' },
            { value: 'daily', label: 'Daily rate' },
          ]}
        />
        {payType === 'monthly' ? (
          <Field label="Monthly salary (₱)">
            <input className="field tabular" inputMode="decimal" value={salary} onChange={(e) => setSalary(e.target.value)} />
          </Field>
        ) : (
          <>
            <div className="grid grid-cols-2 gap-2">
              <Field label="Daily rate (₱)">
                <input className="field tabular" inputMode="decimal" value={dailyRate} onChange={(e) => setDailyRate(e.target.value)} />
              </Field>
              <Field label="Days worked this month">
                <input className="field tabular" inputMode="decimal" value={days} onChange={(e) => setDays(e.target.value)} />
              </Field>
            </div>
            <Field label="Usual work week" hint="PhilHealth uses this to turn a daily rate into a monthly one (DOLE rule).">
              <select className="field" value={emrDays} onChange={(e) => setEmrDays(Number(e.target.value))}>
                {WORK_WEEKS.map((w) => (
                  <option key={w.days} value={w.days}>
                    {w.label}
                  </option>
                ))}
              </select>
            </Field>
          </>
        )}
        <label className="flex items-center gap-2 text-sm text-muted-foreground">
          <input type="checkbox" checked={isMwe} onChange={(e) => setIsMwe(e.target.checked)} className="size-4 accent-[#c3ddbf]" />
          I earn the minimum wage (no withholding tax)
        </label>
      </section>

      <ErrorText error={error} />
      {result && (
        <section aria-live="polite" className={`mt-6 flex flex-col gap-3 ${error ? 'opacity-40' : ''}`}>
          <div className="tile tile-healthy">
            <Wallet size={22} weight="duotone" />
            <p className="mt-2 text-xs">Take-home this month</p>
            <p className="tabular font-display text-[26px] leading-tight">
              <CountUp value={Number(result.net)} />
            </p>
          </div>
          <div className="row">
            <Breakdown b={result} />
          </div>
          <p className="text-xs text-muted-foreground">
            Tables used: SSS {result.rate_versions.sss}, PhilHealth {result.rate_versions.philhealth}, Pag-IBIG {result.rate_versions.pagibig}, BIR{' '}
            {result.rate_versions.bir}. Basic pay only; overtime, allowances and 13th month aren't included.
          </p>
        </section>
      )}

      <section className="mt-10 flex flex-col gap-2">
        <h2 className="text-lg">Paying a small team?</h2>
        <p className="text-sm text-muted-foreground">Run payroll in a few taps and let each employee see their own payslip.</p>
        <PrimaryButton className="mt-2" onClick={() => go('/signup')}>
          Start payroll for my business
        </PrimaryButton>
      </section>
    </Screen>
  )
}

function friendly(e: ApiError): string {
  if (e.code === 'invalid_input') return 'Enter amounts in pesos, like 25000 or 600.50.'
  return e.message
}
