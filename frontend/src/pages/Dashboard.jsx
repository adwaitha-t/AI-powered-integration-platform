import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { ErrorBox, Logo, StatusPill, fmtTime } from '../components/ui'

function nextLink(i) {
  if (i.example) return null
  if (!i.versions?.length) return [`/new?id=${i.id}`, 'Continue setup']
  if (i.status === 'tests_failed' || i.status === 'generated' || i.status === 'checks_failed') return [`/i/${i.id}/test`, i.status === 'tests_failed' ? 'Fix with AI' : 'Run tests']
  if (i.status === 'awaiting_approval') return [`/i/${i.id}/deploy`, 'Review']
  return [`/i/${i.id}/deploy`, 'View']
}

function lastRun(i) {
  if (i.example) return i.last_run
  const r = i.test_runs?.[i.test_runs.length - 1]
  if (!r) return 'Not run yet'
  const ok = r.results.filter((t) => t.status === 'passed').length
  return `${fmtTime(r.started_at)} · ${ok} of ${r.results.length} tests passed`
}

function env(i) {
  if (i.example) return i.environment
  if (i.deployments?.production) return 'Production'
  if (i.deployments?.sandbox) return 'Sandbox'
  return 'None yet'
}

export default function Dashboard() {
  const [items, setItems] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.list().then(setItems).catch((e) => setError(e.message))
  }, [])

  const all = items || []
  const count = (s) => all.filter((i) => i.status === s).length
  const waiting = all.filter((i) => i.status === 'awaiting_approval')

  return (
    <>
      <header className="row between" style={{ alignItems: 'flex-end' }}>
        <div className="stack" style={{ gap: 6, maxWidth: 640 }}>
          <h1>Integrations</h1>
          <p className="muted">Connect any SaaS app from its API docs. AI writes the code, it is tested in a sandbox, and a person approves it before it reaches production.</p>
        </div>
        <Link className="btn btn-p" to="/new">+ New integration</Link>
      </header>
      <ErrorBox error={error} />

      <section className="row" aria-label="Summary">
        <div className="card kpi"><span className="small muted">Live in production</span><span className="v">{count('production')}</span></div>
        <div className="card kpi"><span className="small muted">In sandbox or testing</span><span className="v">{count('sandbox') + count('tests_passed') + count('tests_failed') + count('generated')}</span></div>
        <div className="card kpi"><span className="small muted">Waiting for approval</span><span className="v">{waiting.length}</span></div>
        <div className="card kpi"><span className="small muted">Drafts</span><span className="v">{count('draft')}</span></div>
      </section>

      <section className="card" aria-labelledby="all-h" style={{ overflow: 'hidden' }}>
        <div className="row between" style={{ padding: '18px 20px' }}>
          <h2 id="all-h">All integrations</h2>
          <span className="small muted">Rows marked “Example” are seeded demo data</span>
        </div>
        <div className="tbl-wrap">
          <table className="t">
            <thead>
              <tr>
                <th scope="col" style={{ width: '24%' }}>App</th>
                <th scope="col" style={{ width: '18%' }}>Status</th>
                <th scope="col" style={{ width: '13%' }}>Environment</th>
                <th scope="col" style={{ width: '25%' }}>Last run</th>
                <th scope="col" style={{ width: '20%', textAlign: 'right' }}>Action</th>
              </tr>
            </thead>
            <tbody>
              {items === null && (
                <tr><td colSpan={5} className="muted">Loading…</td></tr>
              )}
              {all.map((i) => {
                const link = nextLink(i)
                return (
                  <tr key={i.id}>
                    <th scope="row">
                      <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                        <Logo name={i.app_name} />
                        {i.app_name}
                        {i.example && <span className="pill gray">Example</span>}
                      </div>
                    </th>
                    <td><StatusPill status={i.status} /></td>
                    <td className="muted">{env(i)}</td>
                    <td className="muted">{lastRun(i)}</td>
                    <td style={{ textAlign: 'right' }}>
                      {link ? <Link to={link[0]} style={{ fontWeight: 600 }}>{link[1]}</Link> : <span className="muted small">Demo only</span>}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </section>

      <section className="row">
        <div className="card pad stack" style={{ flex: '1 1 360px', gap: 14 }}>
          <h2>Waiting for approval</h2>
          {waiting.length === 0 && <p className="muted small">Nothing waiting.</p>}
          {waiting.map((i) => (
            <div key={i.id} className="banner warn" style={{ padding: 16 }}>
              <div className="stack" style={{ gap: 4 }}>
                <strong>{i.app_name} → Production</strong>
                <span className="small">{i.example ? `Requested by ${i.owner}` : `Requested by ${i.approval?.requested_by}, version ${i.approval?.version}`}</span>
              </div>
              {!i.example && <Link className="btn btn-s" to={`/i/${i.id}/deploy`}>Review request</Link>}
            </div>
          ))}
        </div>
        <div className="card pad stack" style={{ flex: '1 1 360px', gap: 14 }}>
          <h2>How a new integration ships</h2>
          <ol style={{ margin: 0, paddingLeft: 20, display: 'grid', gap: 8, fontSize: 14, color: '#374151' }}>
            <li>Paste the app's API docs link</li>
            <li>AI writes the code; automatic checks review it</li>
            <li>Tests run in an isolated sandbox</li>
            <li>A second person approves production</li>
          </ol>
        </div>
      </section>
    </>
  )
}
