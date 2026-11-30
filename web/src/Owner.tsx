// The owner's app: run payroll, manage the team, see the audit trail.
import { ArrowLeft, Check, Copy, Hourglass, UsersThree } from '@phosphor-icons/react'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, ApiError, formatPeso, type AuditEntry, type Employee, type Me, type Run, type RunStatus } from './api'
import { formatDate, periodLabel } from './format'
import { Breakdown, CountUp, ErrorText, Field, PrimaryButton, Screen, SecondaryButton, Segmented } from './ui'

type Tab = 'payroll' | 'team' | 'activity'

export default function Owner({ me, onLogout }: { me: Me; onLogout: () => void }) {
  const [tab, setTab] = useState<Tab>('payroll')
  const [runs, setRuns] = useState<Run[] | null>(null)
  const [employees, setEmployees] = useState<Employee[] | null>(null)
  const [openRunId, setOpenRunId] = useState<string | null>(null)

  const load = useCallback(async () => {
    const [r, e] = await Promise.all([api<Run[]>('GET', '/runs'), api<Employee[]>('GET', '/employees')])
    setRuns(r)
    setEmployees(e)
  }, [])
  useEffect(() => {
    load()
  }, [load])

  const nav = (
    <Segmented
        label="Sections"
        value={tab}
        onChange={(t) => (setTab(t), setOpenRunId(null))}
        options={[
          { value: 'payroll', label: 'Payroll' },
          { value: 'team', label: 'Team' },
          { value: 'activity', label: 'Activity' },
        ]}
      />
  )

  if (!runs || !employees) {
    return <Screen nav={nav}><p className="mt-8 text-sm text-muted-foreground">Loading…</p></Screen>
  }
  const openRun = runs.find((r) => r.id === openRunId)
  return (
    <Screen nav={nav}>
      {tab === 'payroll' &&
        (openRun ? (
          <RunDetail run={openRun} employees={employees} back={() => setOpenRunId(null)} reload={load} />
        ) : (
          <Payroll me={me} runs={runs} employees={employees} open={setOpenRunId} toTeam={() => setTab('team')} reload={load} />
        ))}
      {tab === 'team' && <Team employees={employees} reload={load} />}
      {tab === 'activity' && <Activity />}
      <button onClick={onLogout} className="press mt-12 text-sm text-muted-foreground underline-offset-[3px] hover:text-foreground hover:underline">
        Log out
      </button>
    </Screen>
  )
}

// --- payroll list --------------------------------------------------------------------------

const STATUS: Record<RunStatus, { label: string; dot: string }> = {
  draft: { label: 'Draft', dot: 'bg-attention-chip' },
  review: { label: 'Needs approval', dot: 'bg-attention-chip' },
  approved: { label: 'Approved', dot: 'bg-healthy-chip' },
  voided: { label: 'Voided', dot: 'bg-faint' },
}

function total(run: Run): number {
  return run.payslips.reduce((sum, p) => sum + Number(p.net), 0)
}

/** The period the owner most likely wants to pay next, based on today and existing runs. */
function suggestPeriod(me: Me, runs: Run[]): { month: string; cutoff: 1 | 2 | null; payDate: string } {
  const semi = me.pay_frequency === 'semi_monthly'
  const live = new Set(runs.filter((r) => r.status !== 'voided').map((r) => `${r.period_start.slice(0, 7)}:${r.cutoff}`))
  const today = new Date()
  let year = today.getFullYear()
  let month = today.getMonth() + 1
  let cutoff: 1 | 2 | null = semi ? (today.getDate() <= 15 ? 1 : 2) : null
  const mm = () => `${year}-${String(month).padStart(2, '0')}`
  // Skip periods that already have a live run: the next cutoff, or the next month.
  for (let i = 0; i < 48 && live.has(`${mm()}:${cutoff}`); i++) {
    if (cutoff === 1) {
      cutoff = 2
      continue
    }
    if (semi) cutoff = 1
    month += 1
    if (month > 12) {
      month = 1
      year += 1
    }
  }
  const lastDay = new Date(year, month, 0).getDate()
  return { month: mm(), cutoff, payDate: `${mm()}-${cutoff === 1 ? '15' : String(lastDay)}` }
}

function Payroll({ me, runs, employees, open, toTeam, reload }: { me: Me; runs: Run[]; employees: Employee[]; open: (id: string) => void; toTeam: () => void; reload: () => Promise<void> }) {
  const pending = runs.find((r) => r.status === 'draft' || r.status === 'review')
  const active = employees.filter((e) => e.is_active).length
  const [starting, setStarting] = useState(false)

  const headline = pending
    ? `${periodLabel(pending)} ${pending.status === 'review' ? 'needs your approval' : 'is in progress'}`
    : active === 0
      ? 'Add your team to start'
      : 'No payroll in progress'
  return (
    <>
      <h1 className="mt-8 text-2xl">{headline}</h1>
      <p className="text-sm text-muted-foreground">
        {me.business_name} · pays {me.pay_frequency === 'monthly' ? 'once a month' : 'twice a month'}
      </p>

      <section className="mt-5 grid grid-cols-2 gap-2">
        {pending && (
          <button className="tile tile-attention text-left" onClick={() => open(pending.id)}>
            <Hourglass size={22} weight="duotone" />
            <p className="mt-2 text-xs">{pending.status === 'review' ? 'Review and approve' : 'Finish the draft'}</p>
            <p className="font-display text-[15px]">{periodLabel(pending)}</p>
          </button>
        )}
        <button className={`tile tile-people text-left ${pending ? '' : 'col-span-2'}`} onClick={toTeam}>
          <UsersThree size={22} weight="duotone" />
          <p className="mt-2 text-xs">Active employees</p>
          <p className="tabular font-display text-[26px] leading-tight">{active}</p>
        </button>
      </section>

      {!pending && active > 0 && (
        starting ? (
          <StartRun me={me} runs={runs} cancel={() => setStarting(false)} started={async (id) => (await reload(), open(id))} />
        ) : (
          <PrimaryButton className="mt-4" onClick={() => setStarting(true)}>
            Start payroll
          </PrimaryButton>
        )
      )}
      {active === 0 && (
        <PrimaryButton className="mt-4" onClick={toTeam}>
          Add an employee
        </PrimaryButton>
      )}

      {runs.length > 0 && (
        <>
          <h2 className="mt-8 text-base text-muted-foreground">Payroll history</h2>
          <ul className="stagger mt-2 flex flex-col gap-1.5">
            {runs.map((r) => (
              <li key={r.id}>
                <button className="row flex w-full items-center justify-between gap-3 text-left" onClick={() => open(r.id)}>
                  <span>
                    <span className={`block text-[15px] ${r.status === 'voided' ? 'text-faint line-through' : ''}`}>{periodLabel(r)}</span>
                    <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
                      <span className={`dot ${STATUS[r.status].dot}`} /> {STATUS[r.status].label} · paid {formatDate(r.pay_date)}
                    </span>
                  </span>
                  {r.payslips.length > 0 && <span className="tabular text-sm text-muted-foreground">{formatPeso(total(r))}</span>}
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </>
  )
}

function StartRun({ me, runs, cancel, started }: { me: Me; runs: Run[]; cancel: () => void; started: (id: string) => void }) {
  const suggested = useMemo(() => suggestPeriod(me, runs), [me, runs])
  const [month, setMonth] = useState(suggested.month)
  const [cutoff, setCutoff] = useState<'1' | '2'>(suggested.cutoff === 2 ? '2' : '1')
  const [payDate, setPayDate] = useState(suggested.payDate)
  // One key per "start" attempt: if the network drops and we retry, the server returns the same run.
  const [key] = useState(() => crypto.randomUUID())
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function start() {
    setBusy(true)
    setError(null)
    try {
      const body = { month, pay_date: payDate, cutoff: me.pay_frequency === 'monthly' ? null : Number(cutoff) }
      const run = await api<Run>('POST', '/runs', body, { 'Idempotency-Key': key })
      started(run.id)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not reach the server.')
      setBusy(false)
    }
  }

  return (
    <section className="row mt-4 flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-2">
        <Field label="Month">
          <input className="field bg-background" type="month" value={month} onChange={(e) => setMonth(e.target.value)} />
        </Field>
        <Field label="Pay date">
          <input className="field bg-background" type="date" value={payDate} onChange={(e) => setPayDate(e.target.value)} />
        </Field>
      </div>
      {me.pay_frequency === 'semi_monthly' && (
        <Segmented
          label="Cutoff"
          value={cutoff}
          onChange={setCutoff}
          options={[
            { value: '1', label: '1st to 15th' },
            { value: '2', label: '16th to month end' },
          ]}
        />
      )}
      <ErrorText error={error} />
      <div className="flex gap-2">
        <PrimaryButton onClick={start} disabled={busy}>
          {busy ? 'Starting…' : 'Start this payroll'}
        </PrimaryButton>
        <SecondaryButton onClick={cancel}>Cancel</SecondaryButton>
      </div>
    </section>
  )
}

// --- one run -------------------------------------------------------------------------------

function RunDetail({ run, employees, back, reload }: { run: Run; employees: Employee[]; back: () => void; reload: () => Promise<void> }) {
  const daily = employees.filter((e) => e.is_active && e.pay_type === 'daily')
  const [days, setDays] = useState<Record<string, string>>(() => Object.fromEntries(daily.map((e) => [e.id, run.inputs[e.id] ?? ''])))
  const [voiding, setVoiding] = useState(false)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function act(fn: () => Promise<unknown>) {
    setBusy(true)
    setError(null)
    try {
      await fn()
      await reload()
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not reach the server.')
    } finally {
      setBusy(false)
    }
  }

  const compute = () =>
    act(async () => {
      if (daily.length) {
        const inputs = daily.filter((e) => days[e.id] !== '').map((e) => ({ employee_id: e.id, days_worked: days[e.id] }))
        await api('PUT', `/runs/${run.id}/inputs`, { inputs })
      }
      await api('POST', `/runs/${run.id}/submit`)
    })

  const sum = total(run)
  return (
    <>
      <button onClick={back} className="press mt-6 flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
        <ArrowLeft size={16} /> All payroll
      </button>
      <h1 className="mt-3 text-2xl">{periodLabel(run)}</h1>
      <p className="flex items-center gap-1.5 text-sm text-muted-foreground">
        <span className={`dot ${STATUS[run.status].dot}`} /> {STATUS[run.status].label} · pay date {formatDate(run.pay_date)}
        {run.cutoff ? ` · cutoff ${run.cutoff}` : ''}
      </p>
      {run.cutoff === 1 && run.status !== 'voided' && (
        <p className="mt-1 text-xs text-muted-foreground">SSS, PhilHealth and Pag-IBIG for the whole month come out in cutoff 2.</p>
      )}
      {run.status === 'voided' && <p className="mt-2 text-sm text-muted-foreground">Voided: {run.void_reason}</p>}

      {run.status === 'draft' && (
        <section className="mt-6 flex flex-col gap-3">
          {daily.length > 0 ? (
            <>
              <h2 className="text-base">Days worked this period</h2>
              <ul className="stagger flex flex-col gap-1.5">
                {daily.map((e) => (
                  <li key={e.id} className="row flex items-center justify-between gap-3">
                    <span>
                      <span className="block text-[15px]">{e.full_name}</span>
                      <span className="text-xs text-muted-foreground">{formatPeso(e.rate)} a day</span>
                    </span>
                    <input
                      aria-label={`Days worked by ${e.full_name}`}
                      className="field tabular w-24 bg-background text-right"
                      inputMode="decimal"
                      placeholder="0"
                      value={days[e.id]}
                      onChange={(ev) => setDays({ ...days, [e.id]: ev.target.value })}
                    />
                  </li>
                ))}
              </ul>
            </>
          ) : (
            <p className="text-sm text-muted-foreground">Everyone is monthly-rate, so there's nothing to enter.</p>
          )}
          <ErrorText error={error} />
          <PrimaryButton onClick={compute} disabled={busy}>
            {busy ? 'Computing…' : 'Compute payslips'}
          </PrimaryButton>
        </section>
      )}

      {run.payslips.length > 0 && (
        <section className="mt-6">
          <div className="tile tile-healthy">
            <p className="text-xs">Total take-home for {run.payslips.length} {run.payslips.length === 1 ? 'person' : 'people'}</p>
            <p className="tabular font-display text-[26px] leading-tight">
              <CountUp value={sum} />
            </p>
          </div>
          <ul className="stagger mt-3 flex flex-col gap-1.5">
            {run.payslips.map((p) => (
              <li key={p.id}>
                <details className="row group">
                  <summary className="flex cursor-pointer list-none items-center justify-between gap-3">
                    <span>
                      <span className="block text-[15px]">{p.full_name}</span>
                      <span className="text-xs text-muted-foreground">
                        {p.pay_type === 'daily' ? `${Number(p.days_worked)} days at ${formatPeso(p.rate)}` : `${formatPeso(p.rate)} a month`}
                      </span>
                    </span>
                    <span className="tabular font-display text-[15px]">{formatPeso(p.net)}</span>
                  </summary>
                  <div className="mt-3">
                    <Breakdown b={p} />
                  </div>
                </details>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-muted-foreground">Tap a name to see the breakdown.</p>
        </section>
      )}

      {run.status === 'review' && (
        <section className="mt-5 flex flex-col gap-2">
          <ErrorText error={error} />
          <div className="flex gap-2">
            <PrimaryButton disabled={busy} onClick={() => act(() => api('POST', `/runs/${run.id}/approve`))}>
              <span className="inline-flex items-center gap-1.5">
                <Check size={16} /> Approve payroll
              </span>
            </PrimaryButton>
            <SecondaryButton disabled={busy} onClick={() => act(() => api('POST', `/runs/${run.id}/return-to-draft`))}>
              Edit
            </SecondaryButton>
          </div>
          <p className="text-xs text-muted-foreground">Employees see their payslips once you approve.</p>
        </section>
      )}

      {run.status === 'approved' && (
        <section className="mt-6 flex flex-col gap-2">
          {voiding ? (
            <>
              <Field label="Why are you voiding this payroll?" hint="Payslips stay on record. You can then run this period again.">
                <input className="field" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="For example: wrong days for Ana" />
              </Field>
              <ErrorText error={error} />
              <div className="flex gap-2">
                <button
                  disabled={busy || reason.trim().length < 3}
                  onClick={() => act(() => api('POST', `/runs/${run.id}/void`, { reason }))}
                  className="press rounded-md bg-destructive px-4 py-2.5 font-display text-sm text-[#1a1a1a] disabled:opacity-50"
                >
                  Void payroll
                </button>
                <SecondaryButton onClick={() => setVoiding(false)}>Cancel</SecondaryButton>
              </div>
            </>
          ) : (
            <button onClick={() => setVoiding(true)} className="self-start text-sm text-muted-foreground underline underline-offset-[3px] hover:text-foreground">
              Made a mistake? Void this payroll
            </button>
          )}
        </section>
      )}
    </>
  )
}

// --- team ----------------------------------------------------------------------------------

function Team({ employees, reload }: { employees: Employee[]; reload: () => Promise<void> }) {
  const [adding, setAdding] = useState(employees.length === 0)
  const [invite, setInvite] = useState<{ name: string; url: string } | null>(null)
  const [error, setError] = useState<string | null>(null)

  async function makeInvite(e: Employee) {
    setError(null)
    try {
      const r = await api<{ path: string }>('POST', `/employees/${e.id}/invite`)
      setInvite({ name: e.full_name, url: `${location.origin}${r.path}` })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not reach the server.')
    }
  }

  return (
    <>
      <h1 className="mt-8 text-2xl">
        {employees.length} {employees.length === 1 ? 'employee' : 'employees'}
      </h1>
      <p className="text-sm text-muted-foreground">Invite someone to let them see their own payslips.</p>

      {invite && <InviteLink {...invite} close={() => setInvite(null)} />}
      {adding ? (
        <AddEmployee done={async () => (await reload(), setAdding(false))} cancel={employees.length ? () => setAdding(false) : undefined} />
      ) : (
        <PrimaryButton className="mt-5" onClick={() => setAdding(true)}>
          Add an employee
        </PrimaryButton>
      )}
      <ErrorText error={error} />

      <ul className="stagger mt-5 flex flex-col gap-1.5">
        {employees.map((e) => (
          <li key={e.id} className="row flex items-center justify-between gap-3">
            <span>
              <span className={`block text-[15px] ${e.is_active ? '' : 'text-faint'}`}>{e.full_name}</span>
              <span className="text-xs text-muted-foreground">
                {formatPeso(e.rate)} {e.pay_type === 'daily' ? 'a day' : 'a month'}
                {e.is_mwe ? ' · minimum wage' : ''}
                {e.is_active ? '' : ' · inactive'}
              </span>
            </span>
            {e.has_account ? (
              <span className="chip bg-healthy-chip">Joined</span>
            ) : (
              <button onClick={() => makeInvite(e)} className="press rounded-md bg-background px-3 py-1.5 text-sm hover:bg-accent">
                Invite
              </button>
            )}
          </li>
        ))}
      </ul>
    </>
  )
}

function InviteLink({ name, url, close }: { name: string; url: string; close: () => void }) {
  const [copied, setCopied] = useState(false)
  return (
    <div className="tile tile-connect mt-5 flex flex-col gap-2">
      <p className="text-sm">Send this link to {name}. It works once, for 7 days.</p>
      <p className="break-all rounded-md bg-[#1a1a1a]/10 px-2 py-1.5 font-mono text-xs">{url}</p>
      <div className="flex gap-3">
        <button
          className="press inline-flex items-center gap-1.5 text-sm underline underline-offset-[3px]"
          onClick={async () => (await navigator.clipboard.writeText(url), setCopied(true))}
        >
          {copied ? <Check size={16} className="pop" /> : <Copy size={16} />} {copied ? 'Copied' : 'Copy link'}
        </button>
        <button className="text-sm underline underline-offset-[3px]" onClick={close}>
          Done
        </button>
      </div>
    </div>
  )
}

function AddEmployee({ done, cancel }: { done: () => void; cancel?: () => void }) {
  const [name, setName] = useState('')
  const [payType, setPayType] = useState<'monthly' | 'daily'>('monthly')
  const [rate, setRate] = useState('')
  const [emrDays, setEmrDays] = useState(313)
  const [hiredOn, setHiredOn] = useState(() => new Date().toISOString().slice(0, 10))
  const [isMwe, setIsMwe] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function save(ev: React.FormEvent) {
    ev.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await api('POST', '/employees', {
        full_name: name,
        pay_type: payType,
        rate,
        emr_days: payType === 'daily' ? emrDays : null,
        hired_on: hiredOn,
        is_mwe: isMwe,
      })
      done()
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not reach the server.')
      setBusy(false)
    }
  }

  return (
    <form onSubmit={save} className="row mt-5 flex flex-col gap-4">
      <Field label="Full name">
        <input className="field bg-background" required maxLength={200} value={name} onChange={(e) => setName(e.target.value)} />
      </Field>
      <Segmented
        label="Pay type"
        value={payType}
        onChange={setPayType}
        options={[
          { value: 'monthly', label: 'Monthly rate' },
          { value: 'daily', label: 'Daily rate' },
        ]}
      />
      <div className="grid grid-cols-2 gap-2">
        <Field label={payType === 'daily' ? 'Rate per day (₱)' : 'Rate per month (₱)'}>
          <input className="field tabular bg-background" required inputMode="decimal" value={rate} onChange={(e) => setRate(e.target.value)} />
        </Field>
        <Field label="Hired on">
          <input className="field bg-background" type="date" required value={hiredOn} onChange={(e) => setHiredOn(e.target.value)} />
        </Field>
      </div>
      {payType === 'daily' && (
        <Field label="Usual work week" hint="Used for PhilHealth (DOLE equivalent monthly rate).">
          <select className="field bg-background" value={emrDays} onChange={(e) => setEmrDays(Number(e.target.value))}>
            <option value={313}>6 days a week</option>
            <option value={305}>6 days, special days unpaid</option>
            <option value={261}>5 days a week</option>
            <option value={253}>5 days, special days unpaid</option>
            <option value={395}>Every day, incl. rest days</option>
          </select>
        </Field>
      )}
      <label className="flex items-center gap-2 text-sm text-muted-foreground">
        <input type="checkbox" checked={isMwe} onChange={(e) => setIsMwe(e.target.checked)} className="size-4 accent-[#c3ddbf]" />
        Earns the minimum wage (no withholding tax)
      </label>
      <ErrorText error={error} />
      <div className="flex gap-2">
        <PrimaryButton type="submit" disabled={busy}>
          {busy ? 'Saving…' : 'Save employee'}
        </PrimaryButton>
        {cancel && (
          <SecondaryButton type="button" onClick={cancel}>
            Cancel
          </SecondaryButton>
        )}
      </div>
    </form>
  )
}

// --- activity ------------------------------------------------------------------------------

const ACTIONS: Record<string, string> = {
  'employee.create': 'Added an employee',
  'employee.update': 'Edited an employee',
  'invite.create': 'Created an invite link',
  'invite.accept': 'An employee joined',
  'run.create': 'Started a payroll',
  'run.inputs': 'Entered days worked',
  'run.submit': 'Computed payslips',
  'run.return_to_draft': 'Sent a payroll back to draft',
  'run.approve': 'Approved a payroll',
  'run.void': 'Voided a payroll',
}

function describe(e: AuditEntry): string | null {
  const name = (e.after?.full_name ?? e.before?.full_name) as string | undefined
  if (e.action === 'employee.update' && e.before && e.after) {
    const changed = Object.keys(e.after).filter((k) => k !== 'created_at' && JSON.stringify(e.after![k]) !== JSON.stringify(e.before![k]))
    return `${name}: ${changed.map((k) => `${k.replace('_', ' ')} ${String(e.before![k])} → ${String(e.after![k])}`).join(', ')}`
  }
  if (e.action === 'run.void') return `Reason: ${String(e.after?.reason)}`
  return name ?? null
}

function Activity() {
  const [entries, setEntries] = useState<AuditEntry[] | null>(null)
  useEffect(() => {
    api<AuditEntry[]>('GET', '/audit?limit=100').then(setEntries)
  }, [])
  if (!entries) return <p className="mt-8 text-sm text-muted-foreground">Loading…</p>
  return (
    <>
      <h1 className="mt-8 text-2xl">{entries.length ? 'Everything that changed' : 'Nothing has changed yet'}</h1>
      <p className="text-sm text-muted-foreground">Newest first. This record can't be edited or deleted.</p>
      <ul className="stagger mt-5 flex flex-col gap-1.5">
        {entries.map((e) => (
          <li key={e.id} className="row">
            <span className="block text-[15px]">{ACTIONS[e.action] ?? e.action}</span>
            {describe(e) && <span className="block text-xs text-muted-foreground">{describe(e)}</span>}
            <span className="text-xs text-muted-foreground">{new Date(e.at).toLocaleString('en-PH')}</span>
          </li>
        ))}
      </ul>
    </>
  )
}
