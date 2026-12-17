import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api'
import PendingChange from '../components/PendingChange'
import { Arrow, Busy, ErrorBox, Stepper, fmtTime } from '../components/ui'

const TONE = { passed: 'green', failed: 'red', skipped: 'gray' }

export default function TestRun() {
  const { id } = useParams()
  const [integ, setInteg] = useState(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  useEffect(() => { api.get(id).then(setInteg).catch((e) => setError(e.message)) }, [id])

  const act = async (label, fn) => {
    setBusy(label); setError(''); setMessage('')
    try { await fn() } catch (e) { setError(e.message) } finally { setBusy('') }
  }

  if (!integ) return error ? <ErrorBox error={error} /> : <p className="muted">Loading…</p>
  const runs = integ.test_runs
  const run = runs[runs.length - 1]
  const stale = run && run.hash !== integ.current_hash
  const ok = run ? run.results.filter((r) => r.status === 'passed').length : 0
  const earlierFails = runs.slice(0, -1).filter((r) => !r.passed)

  const runTests = () => act('run', async () => setInteg(await api.test(id)))
  const askFix = () => act('fix', async () => {
    const r = await api.fix(id)
    setInteg(r)
    if (r.message) setMessage(r.message)
  })

  return (
    <>
      <div className="row between" style={{ alignItems: 'flex-end' }}>
        <div className="stack" style={{ gap: 6, maxWidth: 720 }}>
          <span className="small muted"><Link to="/">Integrations</Link> / {integ.app_name}</span>
          <h1>Test results in the sandbox</h1>
          <p className="muted">The code runs in a separate, locked-down process: sandbox token only, no network except {integ.analysis.allowed_host}{run?.mode === 'fake' ? ' (served by a fake API for repeatable tests)' : ''}, and a time limit.</p>
        </div>
        <Busy className="btn btn-s" busy={busy === 'run'} onClick={runTests} disabled={!!integ.pending_fix}>{run ? 'Run tests again' : 'Run tests'}</Busy>
      </div>
      <Stepper integ={integ} current={3} />
      <ErrorBox error={error} />
      {message && <div className="banner info">{message}</div>}

      {!run && <div className="card pad"><p className="muted">No test runs yet. Click Run tests.</p></div>}

      {run && (
        <>
          {stale && <div className="banner warn">The code changed since this run (now version {integ.current_version}). Run the tests again.</div>}
          <section className={`banner ${run.passed ? 'ok' : 'bad'}`}>
            <div className="stack" style={{ gap: 2 }}>
              <strong style={{ fontSize: 16 }}>Run {run.number} {run.passed ? 'passed' : 'failed'}: {ok} of {run.results.length} tests</strong>
              <span className="small">Version {run.version} · {run.duration_s}s · {run.requests} API calls · {fmtTime(run.started_at)}</span>
              {run.error && <span className="small">{run.error}</span>}
            </div>
            {run.passed && !stale ? <span className="pill green" style={{ background: '#fff' }}>Ready to deploy</span>
              : !integ.pending_fix && !stale && (
                <Busy className="btn btn-p" busy={busy === 'fix'} onClick={askFix}>{busy === 'fix' ? 'AI is reading the failures…' : 'Fix with AI'}</Busy>
              )}
          </section>

          <PendingChange integ={integ} onChange={setInteg} />

          {earlierFails.length > 0 && run.passed && (
            <section className="card stack" style={{ padding: '18px 20px', gap: 6 }}>
              <span className="pill amber" style={{ alignSelf: 'flex-start' }}>Earlier runs</span>
              {earlierFails.map((r) => (
                <p key={r.id} className="small muted">Run {r.number} (version {r.version}) failed {r.results.filter((t) => t.status === 'failed').length} test(s); an approved change fixed it.</p>
              ))}
            </section>
          )}

          <section className="card" aria-labelledby="tests-h" style={{ overflow: 'hidden' }}>
            <h2 id="tests-h" style={{ padding: '18px 20px' }}>Tests</h2>
            <div className="tbl-wrap">
              <table className="t">
                <thead>
                  <tr>
                    <th scope="col" style={{ width: '34%' }}>Test</th>
                    <th scope="col" style={{ width: '16%' }}>Covers</th>
                    <th scope="col" style={{ width: '12%' }}>Result</th>
                    <th scope="col" style={{ width: '30%' }}>Detail</th>
                    <th scope="col" style={{ width: '8%', textAlign: 'right' }}>Time</th>
                  </tr>
                </thead>
                <tbody>
                  {run.results.map((t) => (
                    <tr key={t.name}>
                      <th scope="row">{t.name}</th>
                      <td className="muted">{t.covers}</td>
                      <td><span className={`pill ${TONE[t.status]}`}>{t.status[0].toUpperCase() + t.status.slice(1)}</span></td>
                      <td className="small muted">{t.detail}</td>
                      <td className="mono small" style={{ textAlign: 'right' }}>{t.ms} ms</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <div className="row">
            <section className="card" aria-labelledby="prev-h" style={{ flex: '1 1 420px', minWidth: 0, overflow: 'hidden' }}>
              <div className="row between" style={{ padding: '18px 20px' }}><h2 id="prev-h">Sample of the data</h2><span className="small muted">Emails masked</span></div>
              <div className="tbl-wrap">
                <table className="t" style={{ minWidth: 420 }}>
                  <thead><tr><th scope="col" style={{ width: '40%' }}>User</th><th scope="col" style={{ width: '40%' }}>Email</th><th scope="col" style={{ width: '20%' }}>Role</th></tr></thead>
                  <tbody>
                    {run.sample.length === 0 && <tr><td colSpan={3} className="muted small">No data returned.</td></tr>}
                    {run.sample.map((u, k) => (
                      <tr key={k}><th scope="row">{u.name}</th><td className="mono small">{u.email}</td><td>{u.role}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
            <section className="code" aria-label="Run log" style={{ flex: '1 1 380px' }}>
              <div className="bar"><strong>Run log</strong><span>tokens and emails masked</span></div>
              <pre className="mono" style={{ fontSize: 12, maxHeight: 340 }}>{run.logs || 'No log output.'}</pre>
            </section>
          </div>
        </>
      )}

      <div className="row between">
        <Link className="btn btn-s" to={`/i/${id}/code`}>Back to code</Link>
        <Link className="btn btn-p" to={`/i/${id}/deploy`} aria-disabled={!(run?.passed && !stale)}
          style={run?.passed && !stale ? undefined : { opacity: 0.55, pointerEvents: 'none' }}>
          Continue to deploy <Arrow />
        </Link>
      </div>
    </>
  )
}
