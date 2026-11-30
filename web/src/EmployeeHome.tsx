// US7: an employee sees their own approved payslips.
import { Receipt } from '@phosphor-icons/react'
import { useEffect, useState } from 'react'
import { api, formatPeso, type Me, type MyPayslip } from './api'
import { formatDate, periodLabel } from './format'
import { Breakdown, CountUp, Screen } from './ui'

export default function EmployeeHome({ me, onLogout }: { me: Me; onLogout: () => void }) {
  const [slips, setSlips] = useState<MyPayslip[] | null>(null)
  useEffect(() => {
    api<MyPayslip[]>('GET', '/me/payslips').then(setSlips)
  }, [])

  const nav = (
    <button onClick={onLogout} className="press text-sm text-muted-foreground hover:text-foreground">
      Log out
    </button>
  )
  if (!slips) return <Screen nav={nav}><p className="mt-8 text-sm text-muted-foreground">Loading…</p></Screen>

  const [latest, ...older] = slips
  return (
    <Screen nav={nav}>
      <h1 className="mt-8 text-2xl">{latest ? `Paid ${formatDate(latest.pay_date)}` : 'No payslips yet'}</h1>
      <p className="text-sm text-muted-foreground">
        {me.business_name}
        {latest ? '' : ' · your payslips show up here once payroll is approved'}
      </p>

      {latest && (
        <section className="mt-5 flex flex-col gap-3">
          <div className="tile tile-healthy">
            <Receipt size={22} weight="duotone" />
            <p className="mt-2 text-xs">Take-home for {periodLabel(latest)}</p>
            <p className="tabular font-display text-[26px] leading-tight">
              <CountUp value={Number(latest.net)} />
            </p>
          </div>
          <div className="row">
            <Breakdown b={latest} />
            {latest.days_worked !== null && (
              <p className="mt-3 text-xs text-muted-foreground">
                {Number(latest.days_worked)} days at {formatPeso(latest.rate)}
              </p>
            )}
          </div>
        </section>
      )}

      {older.length > 0 && (
        <>
          <h2 className="mt-8 text-base text-muted-foreground">Earlier payslips</h2>
          <ul className="stagger mt-2 flex flex-col gap-1.5">
            {older.map((p) => (
              <li key={p.id}>
                <details className="row">
                  <summary className="flex cursor-pointer list-none items-center justify-between">
                    <span className="text-[15px]">{periodLabel(p)}</span>
                    <span className="tabular font-display text-[15px]">{formatPeso(p.net)}</span>
                  </summary>
                  <div className="mt-3">
                    <Breakdown b={p} />
                  </div>
                </details>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-muted-foreground">Tap a payslip to see the breakdown.</p>
        </>
      )}
    </Screen>
  )
}
