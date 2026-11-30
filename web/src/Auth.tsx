// Log in, sign up (owners), and accept an invite (employees). One short form each.
import { useState, type FormEvent, type ReactNode } from 'react'
import { ApiError, logIn } from './api'
import { ErrorText, Field, PrimaryButton, Screen, Segmented } from './ui'

function useSubmit(action: () => Promise<void>) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await action()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not reach the server.')
      setBusy(false)
    }
  }
  return { busy, error, onSubmit }
}

function AuthScreen({ title, sub, children, footer }: { title: string; sub: string; children: ReactNode; footer?: ReactNode }) {
  return (
    <Screen>
      <h1 className="mt-8 text-2xl">{title}</h1>
      <p className="text-sm text-muted-foreground">{sub}</p>
      {children}
      {footer && <p className="mt-6 text-sm text-muted-foreground">{footer}</p>}
    </Screen>
  )
}

function Link({ to, go, children }: { to: string; go: (p: string) => void; children: ReactNode }) {
  return (
    <a href={to} onClick={(e) => (e.preventDefault(), go(to))} className="text-foreground underline underline-offset-[3px]">
      {children}
    </a>
  )
}

export function Login({ go, done }: { go: (p: string) => void; done: () => void }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const { busy, error, onSubmit } = useSubmit(async () => {
    await logIn('/auth/login', { email, password })
    done()
  })
  return (
    <AuthScreen title="Log in" sub="Owners and employees use the same door." footer={<>New here? <Link to="/signup" go={go}>Set up your business</Link></>}>
      <form onSubmit={onSubmit} className="mt-6 flex flex-col gap-4">
        <Field label="Email">
          <input className="field" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Field label="Password">
          <input className="field" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <ErrorText error={error} />
        <PrimaryButton type="submit" disabled={busy}>
          {busy ? 'Logging in…' : 'Log in'}
        </PrimaryButton>
      </form>
    </AuthScreen>
  )
}

export function Signup({ go, done }: { go: (p: string) => void; done: () => void }) {
  const [businessName, setBusinessName] = useState('')
  const [frequency, setFrequency] = useState<'semi_monthly' | 'monthly'>('semi_monthly')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const { busy, error, onSubmit } = useSubmit(async () => {
    await logIn('/auth/signup', { business_name: businessName, pay_frequency: frequency, email, password })
    done()
  })
  return (
    <AuthScreen title="Set up your business" sub="One minute. Then add your team and run payroll." footer={<>Already have an account? <Link to="/login" go={go}>Log in</Link></>}>
      <form onSubmit={onSubmit} className="mt-6 flex flex-col gap-4">
        <Field label="Business name">
          <input className="field" required maxLength={200} value={businessName} onChange={(e) => setBusinessName(e.target.value)} />
        </Field>
        <Field label="You pay your team" hint="Twice a month means the 15th and the end of the month.">
          <Segmented
            label="Pay frequency"
            value={frequency}
            onChange={setFrequency}
            options={[
              { value: 'semi_monthly', label: 'Twice a month' },
              { value: 'monthly', label: 'Once a month' },
            ]}
          />
        </Field>
        <Field label="Your email">
          <input className="field" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Field label="Password" hint="At least 10 characters.">
          <input className="field" type="password" autoComplete="new-password" required minLength={10} value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <ErrorText error={error} />
        <PrimaryButton type="submit" disabled={busy}>
          {busy ? 'Setting up…' : 'Create my business'}
        </PrimaryButton>
      </form>
    </AuthScreen>
  )
}

export function AcceptInvite({ token, done }: { token: string; done: () => void }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const { busy, error, onSubmit } = useSubmit(async () => {
    await logIn(`/invites/${encodeURIComponent(token)}/accept`, { email, password })
    done()
  })
  return (
    <AuthScreen title="See your payslips" sub="Your employer invited you. Pick an email and password to log in with.">
      <form onSubmit={onSubmit} className="mt-6 flex flex-col gap-4">
        <Field label="Email">
          <input className="field" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Field label="Password" hint="At least 10 characters.">
          <input className="field" type="password" autoComplete="new-password" required minLength={10} value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <ErrorText error={error} />
        <PrimaryButton type="submit" disabled={busy}>
          {busy ? 'Joining…' : 'Join'}
        </PrimaryButton>
      </form>
    </AuthScreen>
  )
}
