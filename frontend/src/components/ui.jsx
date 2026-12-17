import { Link, NavLink } from 'react-router-dom'

export const STATUS = {
  draft: ['Draft', 'gray'],
  generated: ['Code ready', 'indigo'],
  checks_failed: ['Checks failed', 'red'],
  tests_failed: ['Tests failing', 'red'],
  tests_passed: ['Tests passed', 'green'],
  sandbox: ['In sandbox', 'indigo'],
  awaiting_approval: ['Waiting for approval', 'amber'],
  production: ['Live', 'green'],
}

export function StatusPill({ status }) {
  const [label, tone] = STATUS[status] || [status, 'gray']
  return <span className={`pill ${tone}`}>{label}</span>
}

export function Check({ ok = true, children }) {
  return (
    <div className="check">
      <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" style={{ flex: 'none', marginTop: 1 }}>
        {ok ? (
          <>
            <circle cx="8" cy="8" r="7" fill="#ECFDF5" />
            <path d="M4.8 8.2l2.1 2.1 4.3-4.6" stroke="#047857" strokeWidth="1.7" fill="none" strokeLinecap="round" />
          </>
        ) : (
          <>
            <circle cx="8" cy="8" r="7" fill="#FEF2F2" />
            <path d="M5.5 5.5l5 5M10.5 5.5l-5 5" stroke="#B91C1C" strokeWidth="1.7" strokeLinecap="round" />
          </>
        )}
      </svg>
      <span>{children}</span>
    </div>
  )
}

export function Spinner() {
  return <span className="spinner" aria-hidden="true" />
}

export function Busy({ busy, children, ...props }) {
  return (
    <button {...props} disabled={busy || props.disabled}>
      {busy && <Spinner />}
      {children}
    </button>
  )
}

export function ErrorBox({ error }) {
  if (!error) return null
  return <div className="error" role="alert">{error}</div>
}

export function Arrow() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
      <path d="M3 8h10M9 4l4 4-4 4" stroke="currentColor" strokeWidth="2" fill="none" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

export function Logo({ name }) {
  const palette = [['#E0F2FE', '#075985'], ['#DBEAFE', '#1E40AF'], ['#F3E8FF', '#6B21A8'], ['#FEF3C7', '#92400E'], ['#F3F4F6', '#111827']]
  const [bg, fg] = palette[(name || '?').charCodeAt(0) % palette.length]
  return <span className="logo" style={{ background: bg, color: fg }}>{(name || '?')[0]}</span>
}

export function Stepper({ integ, current }) {
  const id = integ?.id
  const hasCode = !!integ?.versions?.length
  const runs = integ?.test_runs || []
  const passed = runs.some((r) => r.passed && r.hash === integ?.current_hash)
  const steps = [
    { n: 1, label: 'API docs and auth', to: id ? `/new?id=${id}` : '/new', done: !!id },
    { n: 2, label: 'Generate code', to: `/i/${id}/code`, done: hasCode, locked: !id },
    { n: 3, label: 'Test in sandbox', to: `/i/${id}/test`, done: passed, locked: !hasCode },
    { n: 4, label: 'Deploy', to: `/i/${id}/deploy`, done: integ?.status === 'production', locked: !hasCode },
  ]
  return (
    <ol className="steps" aria-label="Setup steps">
      {steps.map((s) => {
        const isCur = s.n === current
        const cls = `step ${isCur ? 'current' : s.done ? 'done' : ''} ${s.locked ? 'locked' : ''}`
        return (
          <li key={s.n}>
            <Link className={cls} to={s.to} aria-current={isCur ? 'step' : undefined} aria-disabled={s.locked || undefined}>
              <span className="num">{s.done && !isCur ? '✓' : s.n}</span>
              {s.label}
            </Link>
          </li>
        )
      })}
    </ol>
  )
}

export function Sidebar({ users, user, onUser, health }) {
  return (
    <nav className="nav" aria-label="Main">
      <div className="brand">
        <svg width="28" height="28" viewBox="0 0 28 28" aria-hidden="true">
          <rect width="28" height="28" rx="7" fill="#4338CA" />
          <path d="M9 10l-3 4 3 4M19 10l3 4-3 4M15.5 8l-3 12" stroke="#fff" strokeWidth="2" fill="none" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        Integration Builder
      </div>
      <NavLink to="/" end>Dashboard</NavLink>
      <NavLink to="/new">New integration</NavLink>
      <NavLink to="/audit">Audit log</NavLink>
      <div className="foot">
        <label htmlFor="who" style={{ color: '#CBD5E1' }}>Signed in as (demo)</label>
        <select id="who" value={user?.id || 'alex'} onChange={(e) => onUser(e.target.value)}>
          {users.map((u) => (
            <option key={u.id} value={u.id}>{u.name} · {u.title}</option>
          ))}
        </select>
        {health && (
          <span>
            AI:{' '}
            <span className="mode" style={{ background: health.ai_mode === 'gemini' ? '#064E3B' : '#78350F', color: '#fff' }}>
              {health.ai_mode === 'gemini' ? health.model : 'Sample mode'}
            </span>
          </span>
        )}
      </div>
    </nav>
  )
}

export function fmtTime(ts) {
  if (!ts) return ''
  return new Date(ts * 1000).toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
}
