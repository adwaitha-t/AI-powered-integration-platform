import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { Arrow, Busy, ErrorBox, Stepper } from '../components/ui'

const CALENDLY = 'https://developer.calendly.com/api-docs/4b402d5ab3edd-calendly-developer'
const KNOWN = [
  ['Calendly', CALENDLY],
  ['Zoom', 'https://developers.zoom.us/docs/api/'],
  ['Slack', 'https://api.slack.com/methods'],
  ['Notion', 'https://developers.notion.com/reference/intro'],
  ['HubSpot', 'https://developers.hubspot.com/docs/api/overview'],
]
const OUTPUTS = ['API client', 'Auth setup', 'Users and usage data', 'Error handling', 'Pagination', 'Logging']

export default function NewIntegration({ user }) {
  const [params, setParams] = useSearchParams()
  const navigate = useNavigate()
  const [url, setUrl] = useState(CALENDLY)
  const [integ, setInteg] = useState(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [token, setToken] = useState('')
  const id = params.get('id')

  useEffect(() => {
    if (id) api.get(id).then((i) => { setInteg(i); setUrl(i.doc_url) }).catch((e) => setError(e.message))
  }, [id])

  const act = async (label, fn) => {
    setBusy(label)
    setError('')
    try {
      return await fn()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy('')
    }
  }

  const readDocs = () => act('read', async () => {
    const i = await api.create(url)
    setInteg(i)
    setParams({ id: i.id })
  })

  const sel = integ?.selections
  const save = (patch) => act('save', async () => setInteg(await api.selections(integ.id, { ...sel, ...patch })))
  const toggle = (list, item) => (list.includes(item) ? list.filter((x) => x !== item) : [...list, item])

  const generate = () => act('gen', async () => {
    if (token) await api.secret(integ.id, 'sandbox', token)
    await api.generate(integ.id)
    navigate(`/i/${integ.id}/code`)
  })

  const a = integ?.analysis
  return (
    <>
      <div className="stack" style={{ gap: 6 }}>
        <span className="small muted"><Link to="/">Integrations</Link> / New integration</span>
        <h1>Start from the API docs</h1>
        <p className="muted">Paste a link to the app's developer docs. The AI reads them and works out the endpoints, sign-in method, paging and rate limits.</p>
      </div>
      <Stepper integ={integ} current={1} />
      <ErrorBox error={error} />

      <section className="card pad stack">
        <label htmlFor="docurl" style={{ fontWeight: 600, fontSize: 15 }}>API documentation URL</label>
        <div className="row" style={{ gap: 10 }}>
          <input id="docurl" className="field mono" style={{ flex: '1 1 420px', minWidth: 0, fontSize: 13 }} value={url} onChange={(e) => setUrl(e.target.value)} />
          <Busy className="btn btn-p" busy={busy === 'read'} onClick={readDocs} disabled={!url}>
            {busy === 'read' ? 'Reading docs…' : integ ? 'Read again' : 'Read docs'}
          </Busy>
        </div>
        <div className="row small muted" style={{ gap: 8, alignItems: 'center' }}>
          Or pick a known app:
          {KNOWN.map(([name, u]) => (
            <button key={name} type="button" aria-pressed={url === u}
              onClick={() => setUrl(u)}
              style={{ minHeight: 36, padding: '0 14px', borderRadius: 999, font: '500 13px Inter, sans-serif', cursor: 'pointer',
                border: `1px solid ${url === u ? '#4338CA' : '#D1D5DB'}`, background: url === u ? '#4338CA' : '#fff', color: url === u ? '#fff' : '#111827' }}>
              {name}
            </button>
          ))}
        </div>
        {user?.role === 'approver' && <p className="small muted">You're signed in as an approver. Switch to the builder in the sidebar to create integrations.</p>}
      </section>

      {a && (
        <>
          <section className="card pad stack" style={{ gap: 18 }}>
            <div className="row between">
              <h2>What the AI found in the {a.app_name} docs</h2>
              <span className={`pill ${a.confidence === 'high' ? 'green' : 'amber'}`}>Confidence: {a.confidence} · {a.api_version}</span>
            </div>
            <div className="row" style={{ gap: 12 }}>
              <div className="fact"><span className="k">Base URL</span><span className="mono small">{a.base_url}</span></div>
              <div className="fact"><span className="k">Sign-in</span><span style={{ fontSize: 14 }}>{a.auth?.methods?.map((m) => m.name).join(' or ')}</span></div>
              <div className="fact"><span className="k">Paging</span><span style={{ fontSize: 14 }}>{a.pagination?.style}{a.pagination?.page_size_max ? `, up to ${a.pagination.page_size_max} per page` : ''}</span></div>
              <div className="fact"><span className="k">Rate limits</span><span style={{ fontSize: 14 }}>{a.rate_limits?.notes}</span></div>
            </div>
            {a.fetch_note && <p className="small muted">Docs fetch: {a.fetch_note}</p>}
            {a.warnings?.length > 0 && (
              <div className="banner warn" style={{ display: 'block' }}>
                <strong className="small">Check these before you go on</strong>
                <ul style={{ margin: '6px 0 0', paddingLeft: 18, fontSize: 13 }}>{a.warnings.map((w, k) => <li key={k}>{w}</li>)}</ul>
              </div>
            )}
            <fieldset style={{ border: 0, margin: 0, padding: 0 }} className="stack">
              <legend style={{ fontWeight: 600, fontSize: 15, paddingBottom: 10 }}>
                Endpoints to use <span className="small muted" style={{ fontWeight: 400 }}>· read-only, picked for users and usage data</span>
              </legend>
              {a.endpoints.map((e) => {
                const on = sel.endpoints.includes(e.path)
                return (
                  <label key={e.path} className={`chk ${on ? 'on' : ''}`} style={{ marginBottom: 10 }}>
                    <input type="checkbox" checked={on} onChange={() => save({ endpoints: toggle(sel.endpoints, e.path) })} />
                    <span className="stack" style={{ gap: 2 }}>
                      <span className="mono" style={{ fontSize: 13, fontWeight: 500 }}>{e.method} {e.path}</span>
                      <span className="small muted">{e.purpose}{e.docs_ref ? ` · ${e.docs_ref}` : ''}</span>
                    </span>
                  </label>
                )
              })}
            </fieldset>
          </section>

          <div className="row">
            <section className="card pad stack" style={{ flex: '1 1 360px', gap: 12 }}>
              <h2>What to generate</h2>
              {OUTPUTS.map((o) => (
                <label key={o} className={`chk ${sel.outputs.includes(o) ? 'on' : ''}`}>
                  <input type="checkbox" checked={sel.outputs.includes(o)} onChange={() => save({ outputs: toggle(sel.outputs, o) })} />
                  {o}
                </label>
              ))}
              <label htmlFor="lang" className="lbl">Language</label>
              <select id="lang" className="field" value={sel.language} onChange={(e) => save({ language: e.target.value })}>
                <option>Python 3.11</option>
              </select>
            </section>

            <section className="card pad stack" style={{ flex: '1 1 360px', gap: 14 }}>
              <h2>Authentication</h2>
              <div role="radiogroup" aria-label="Sign-in method" className="stack" style={{ gap: 10 }}>
                {a.auth.methods.map((m) => (
                  <button key={m.id} type="button" role="radio" aria-checked={sel.auth_method === m.id}
                    className={`radio ${sel.auth_method === m.id ? 'on' : ''}`} onClick={() => save({ auth_method: m.id })}>
                    <span className="dot" />
                    <span className="stack" style={{ gap: 2 }}>
                      <strong style={{ fontSize: 14 }}>{m.name}</strong>
                      <span className="small muted">{m.notes}</span>
                    </span>
                  </button>
                ))}
              </div>
              <label htmlFor="tok" className="lbl">Sandbox token {integ.secrets?.sandbox && <span className="pill green">Stored</span>}</label>
              <input id="tok" type="password" className="field" autoComplete="off" value={token} onChange={(e) => setToken(e.target.value)}
                placeholder={integ.secrets?.sandbox ? 'Stored in the vault; type to replace' : 'Optional for Calendly: tests use a fake API'} />
              <div className="banner ok" style={{ padding: '12px 14px', fontSize: 13, lineHeight: 1.5 }}>
                Saved to the encrypted vault. The AI never sees it; the code reads <span className="mono">vault://{integ.id}/sandbox</span> at run time. Production uses a separate token, added by an approver.
              </div>
            </section>
          </div>

          <div className="row between">
            <Link className="btn btn-s" to="/">Back</Link>
            <Busy className="btn btn-p" busy={busy === 'gen'} onClick={generate} disabled={!sel.endpoints.length}>
              {busy === 'gen' ? 'Generating code…' : 'Generate code'} <Arrow />
            </Busy>
          </div>
        </>
      )}
    </>
  )
}
