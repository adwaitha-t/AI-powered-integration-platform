import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api'
import PendingChange from '../components/PendingChange'
import { Arrow, Busy, Check, ErrorBox, Stepper } from '../components/ui'

const ROLES = {
  'client.py': 'API client', 'auth.py': 'Auth setup', 'users.py': 'Users', 'usage.py': 'Usage data',
  'pagination.py': 'Pagination', 'errors.py': 'Error handling', 'logger.py': 'Logging',
}

export default function Generate() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [integ, setInteg] = useState(null)
  const [file, setFile] = useState('client.py')
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [ask, setAsk] = useState('')
  const [showAsk, setShowAsk] = useState(false)

  useEffect(() => { api.get(id).then(setInteg).catch((e) => setError(e.message)) }, [id])

  const act = async (label, fn) => {
    setBusy(label); setError(''); setMessage('')
    try { await fn() } catch (e) { setError(e.message) } finally { setBusy('') }
  }

  if (!integ) return error ? <ErrorBox error={error} /> : <p className="muted">Loading…</p>
  const v = integ.versions[integ.versions.length - 1]
  if (!v) {
    return (
      <>
        <Stepper integ={integ} current={2} />
        <div className="card pad stack">
          <p>No code yet.</p>
          <Busy className="btn btn-p" busy={busy === 'gen'} onClick={() => act('gen', async () => setInteg(await api.generate(id)))}>Generate code</Busy>
          <ErrorBox error={error} />
        </div>
      </>
    )
  }
  const lines = Object.values(v.files).reduce((n, c) => n + c.split('\n').length, 0)

  return (
    <>
      <div className="row between" style={{ alignItems: 'flex-end' }}>
        <div className="stack" style={{ gap: 6 }}>
          <span className="small muted"><Link to="/">Integrations</Link> / {integ.app_name}</span>
          <h1>Review the generated code</h1>
          <p className="muted">Version {v.version} · {Object.keys(v.files).length} files · {lines} lines · written by {v.model}</p>
        </div>
        <div className="row" style={{ gap: 10 }}>
          <button className="btn btn-s" type="button" onClick={() => setShowAsk((s) => !s)}>Ask AI to change something</button>
          <Busy className="btn btn-s" busy={busy === 'gen'} onClick={() => act('gen', async () => setInteg(await api.generate(id)))}>Regenerate</Busy>
        </div>
      </div>
      <Stepper integ={integ} current={2} />
      <ErrorBox error={error} />
      {message && <div className="banner info">{message}</div>}

      {showAsk && (
        <section className="card pad stack" style={{ gap: 10 }}>
          <label htmlFor="ask" className="lbl">What should the AI change?</label>
          <textarea id="ask" className="field" rows={2} value={ask} onChange={(e) => setAsk(e.target.value)}
            placeholder="For example: also return each user's timezone" />
          <div>
            <Busy className="btn btn-p" busy={busy === 'ask'} disabled={ask.trim().length < 3}
              onClick={() => act('ask', async () => {
                const r = await api.revise(id, ask)
                setInteg(r)
                if (r.message) setMessage(r.message)
                setShowAsk(false)
              })}>Propose change</Busy>
          </div>
        </section>
      )}

      <PendingChange integ={integ} onChange={setInteg} />

      <div className="row" style={{ alignItems: 'stretch' }}>
        <section className="card" aria-label="Files" style={{ flex: '1 1 200px', padding: 12, alignSelf: 'flex-start' }}>
          <div className="small muted" style={{ fontWeight: 600, textTransform: 'uppercase', letterSpacing: '.04em', padding: '6px 8px' }}>integration/</div>
          {Object.keys(v.files).map((name) => (
            <button key={name} type="button" className={`filebtn ${file === name ? 'on' : ''}`} aria-pressed={file === name} onClick={() => setFile(name)}>
              <span className="mono small">{name}</span>
              <span className="small muted" style={{ fontSize: 12 }}>{ROLES[name]}</span>
            </button>
          ))}
        </section>
        <section className="code" aria-label="Code" style={{ flex: '999 1 460px' }}>
          <div className="bar"><span className="mono">{file}</span><span>{ROLES[file]} · Python 3.11</span></div>
          <pre className="mono" style={{ minHeight: 480 }}>{v.files[file]}</pre>
        </section>
        <aside className="stack" style={{ flex: '1 1 280px' }}>
          <section className="card stack" style={{ padding: 18, gap: 12 }}>
            <div className="row between"><h3>Automatic checks</h3><span className={`pill ${v.validation.passed ? 'green' : 'red'}`}>{v.validation.passed ? 'Passed' : 'Failed'}</span></div>
            {v.validation.checks.map((c) => (
              <div key={c.id}>
                <Check ok={c.passed}>{c.label}</Check>
                {!c.passed && <ul className="small" style={{ margin: '4px 0 0 26px', paddingLeft: 14, color: '#991B1B' }}>{c.details.map((d, k) => <li key={k}>{d}</li>)}</ul>}
              </div>
            ))}
          </section>
          {v.review && (
            <section className="card stack" style={{ padding: 18, gap: 10 }}>
              <h3>AI review</h3>
              <p className="small muted" style={{ lineHeight: 1.5 }}>{v.review.summary}</p>
              {v.review.issues.map((i, k) => (
                <div key={k} className="small" style={{ lineHeight: 1.5 }}>
                  <span className={`pill ${i.severity === 'high' ? 'red' : i.severity === 'medium' ? 'amber' : 'gray'}`}>{i.severity}</span>{' '}
                  <span className="mono">{i.file}</span> {i.message}
                </div>
              ))}
            </section>
          )}
          {integ.endpoint_refs?.length > 0 && (
            <section className="card stack" style={{ padding: 18, gap: 8 }}>
              <h3>Traced to the docs</h3>
              {integ.endpoint_refs.map((r) => (
                <a key={r.path} href={integ.doc_url} target="_blank" rel="noreferrer" className="mono" style={{ fontSize: 12 }}>{r.path} → {r.docs_ref}</a>
              ))}
            </section>
          )}
          <div className="banner info" style={{ padding: '14px 16px', fontSize: 13 }}>Read-only by design: the checks reject any code that could create, change or delete data.</div>
        </aside>
      </div>

      <div className="row between">
        <Link className="btn btn-s" to={`/new?id=${id}`}>Back</Link>
        <Busy className="btn btn-p" busy={busy === 'test'} disabled={!v.validation.passed || !!integ.pending_fix}
          onClick={() => act('test', async () => { await api.test(id); navigate(`/i/${id}/test`) })}>
          {busy === 'test' ? 'Running tests…' : 'Run tests in sandbox'} <Arrow />
        </Busy>
      </div>
    </>
  )
}
