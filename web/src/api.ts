// The only place that talks to the server.
// The access token lives in memory only (never localStorage), so a script injected into the page
// can't read it from storage. The refresh token is an HttpOnly cookie the browser handles.

export type Money = string // the API sends money as exact decimal strings, e.g. "22611.20"

export interface Breakdown {
  gross: Money
  sss: Money
  philhealth: Money
  pagibig: Money
  taxable: Money
  withholding_tax: Money
  net: Money
  rate_versions: Record<string, string>
}

export interface Me {
  id: string
  email: string
  role: 'owner' | 'employee'
  employee_id: string | null
  business_name: string
  pay_frequency: 'monthly' | 'semi_monthly'
}

export interface Employee {
  id: string
  full_name: string
  pay_type: 'monthly' | 'daily'
  rate: Money
  emr_days: number | null
  is_mwe: boolean
  hired_on: string
  is_active: boolean
  has_account: boolean
}

export interface Payslip extends Breakdown {
  id: string
  employee_id: string
  full_name: string
  pay_type: 'monthly' | 'daily'
  rate: Money
  days_worked: Money | null
}

export interface MyPayslip extends Payslip {
  period_start: string
  period_end: string
  pay_date: string
}

export type RunStatus = 'draft' | 'review' | 'approved' | 'voided'

export interface Run {
  id: string
  period_start: string
  period_end: string
  cutoff: 1 | 2 | null
  pay_date: string
  status: RunStatus
  void_reason: string | null
  inputs: Record<string, Money>
  payslips: Payslip[]
}

export interface AuditEntry {
  id: string
  action: string
  entity_type: string
  before: Record<string, unknown> | null
  after: Record<string, unknown> | null
  at: string
}

export class ApiError extends Error {
  status: number
  code: string
  constructor(status: number, code: string, message: string) {
    super(message)
    this.status = status
    this.code = code
  }
}

let accessToken: string | null = null

async function send(method: string, path: string, body?: unknown, headers: Record<string, string> = {}) {
  return fetch(`/api/v1${path}`, {
    method,
    credentials: 'same-origin',
    headers: {
      ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      ...headers,
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
}

async function parse<T>(r: Response): Promise<T> {
  if (r.status === 204) return undefined as T
  const data = await r.json().catch(() => null)
  if (!r.ok) {
    const e = data?.error ?? { code: 'error', message: `Request failed (${r.status})` }
    throw new ApiError(r.status, e.code, e.message)
  }
  return data as T
}

/** Swap the refresh cookie for a new access token. False means "not logged in". */
export async function refresh(): Promise<boolean> {
  const r = await send('POST', '/auth/refresh')
  if (!r.ok) {
    accessToken = null
    return false
  }
  accessToken = (await r.json()).access_token
  return true
}

/** Call the API. If the access token expired, refresh once and retry. */
export async function api<T>(method: string, path: string, body?: unknown, headers?: Record<string, string>): Promise<T> {
  let r = await send(method, path, body, headers)
  if (r.status === 401 && accessToken && (await refresh())) {
    r = await send(method, path, body, headers)
  }
  return parse<T>(r)
}

export async function logIn(path: string, body: unknown): Promise<void> {
  const { access_token } = await parse<{ access_token: string }>(await send('POST', path, body))
  accessToken = access_token
}

export async function logOut(): Promise<void> {
  await send('POST', '/auth/logout')
  accessToken = null
}

const peso = new Intl.NumberFormat('en-PH', { style: 'currency', currency: 'PHP' })

/** Display only. Math always happens on the server in exact decimals. */
export function formatPeso(amount: Money | number): string {
  return peso.format(Number(amount))
}
