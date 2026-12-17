import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api'
import { Busy, Check, ErrorBox, Stepper, fmtTime } from '../components/ui'

const SCHEDULES = ['Every 6 hours', 'Daily at 02:00', 'Every hour']

export default function Deploy({ user, users }) {
  const { id } = useParams()
  const [integ, setInteg] = useState(null)
  const [audit, setAudit] = useState([])
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [schedule, setSchedule] = useState(SCHEDULES[0])
  const [approver, setApprover] = useState('sam')
  const [note, setNote] = useState('')
  const [prodToken, setProdToken] = useState('')
  const [comment, setComment] = useState('')

  const load = async () => {
    const [i, a] = await Promise.all([api.get(id), api.audit(id)])
    setInteg(i)
    setAudit(a)
    setNote((n) => n || `Pulls ${i.app_name} users and usage for license reviews.`)
  }
  useEffect(() => { load().catch((e) => setError(e.message)) }, [id])

  const act = async (label, fn) => {
    setBusy(label); setError('')
    try { await fn(); await load() } catch (e) { setError(e.message) } finally { setBusy('') }
  }

  if (!integ) return error ? <ErrorBox error={error} /> : <p className="muted">Loading…</p>

  const perms = new Set(user?.permissions || [])
  const appr = integ.approval || {}
  const runs = integ.test_runs
  const passedRun = [...runs].reverse().find((r) => r.passed && r.hash === integ.current_hash)
  const sb = integ.deployments.sandbox
  const prod = integ.deployments.production
  const sbCurrent = sb && sb.hash === integ.current_hash
  const stageIdx = prod ? 4 : appr.status === 'requested' ? 2 : sbCurrent ? 2 : passedRun ? 1 : 1
  const stages = [
    ['Draft', `Code version ${integ.current_version}`],
    ['Sandbox', sbCurrent ? `Live on test data, ${sb.schedule.toLowerCase()}` : 'Not deployed yet'],
    ['Approval', appr.status === 'requested' ? `Waiting for ${users.find((u) => u.id === appr.approver)?.name || appr.approver}`
      : appr.status === 'approved' ? 'Approved' : appr.status === 'rejected' ? 'Rejected, see audit trail' : 'Not requested yet'],
    ['Production', prod ? `Live · version ${prod.version}` : 'Locked until approved'],
  ]
  const isRequester = appr.requested_by === user?.id
  const approverUsers = users.filter((u) => u.role !== 'builder' && u.id !== user?.id)
  const allowedEndpoints = integ.analysis.endpoints.filter((e) => integ.selections.endpoints.includes(e.path))

  return (
    <>
      <div className="stack" style={{ gap: 6 }}>
        <span className="small muted"><Link to="/">Integrations</Link> / {integ.app_name}</span>
        <h1>Deploy {integ.app_name}</h1>
        <p className="muted">First it runs in the sandbox. Production needs a separate token and a second person's approval.</p>
      </div>
      <Stepper integ={integ} current={4} />
      <ErrorBox error={error} />

      <section className="card row" aria-label="Release path" style={{ padding: 20, gap: 12 }}>
        {stages.map(([name, sub], i) => (
          <div key={name} className={`stage ${i < stageIdx ? 'done' : i === stageIdx ? 'cur' : ''}`}>
            <span className="dot">{i < stageIdx ? '✓' : i + 1}</span>
            <span className="stack" style={{ gap: 2, minWidth: 0 }}><strong style={{ fontSize: 14 }}>{name}</strong><span className="small muted">{sub}</span></span>
          </div>
        ))}
      </section>

      <div className="row" style={{ alignItems: 'flex-start' }}>
        <div className="stack" style={{ flex: '3 1 420px' }}>
          {/* Sandbox deployment */}
          <section className="card pad stack" style={{ gap: 14 }}>
            <div className="row between"><h2>Sandbox deployment</h2>{sbCurrent ? <span className="pill green">Deployed · v{sb.version}</span> : <span className="pill gray">Not deployed</span>}</div>
            {!passedRun && <p className="small muted">The current code has no passing sandbox run. <Link to={`/i/${id}/test`}>Run the tests</Link> first.</p>}
            {passedRun && !sbCurrent && (
              <div className="row" style={{ alignItems: 'flex-end', gap: 12 }}>
                <div className="stack" style={{ gap: 6, flex: '1 1 200px' }}>
                  <label htmlFor="sched" className="lbl">Sync schedule</label>
                  <select id="sched" className="field" value={schedule} onChange={(e) => setSchedule(e.target.value)}>{SCHEDULES.map((s) => <option key={s}>{s}</option>)}</select>
                </div>
                <Busy className="btn btn-p" busy={busy === 'sb'} disabled={!perms.has('deploy:sandbox')}
                  onClick={() => act('sb', () => api.deploySandbox(id, schedule))}>Deploy to sandbox</Busy>
              </div>
            )}
            {sbCurrent && <p className="small muted">Running version {sb.version} on sandbox data, {sb.schedule.toLowerCase()}. Deployed {fmtTime(sb.at)}.</p>}
          </section>

          {/* Production approval */}
          <section className="card pad stack">
            <div className="row between">
              <h2>Production approval</h2>
              <span className={`pill ${prod ? 'green' : appr.status === 'requested' ? 'amber' : appr.status === 'rejected' ? 'red' : 'gray'}`}>
                {prod ? 'Approved · live' : appr.status === 'requested' ? 'Waiting for approval' : appr.status === 'rejected' ? 'Rejected' : 'Not requested'}
              </span>
            </div>
            <div className="stack" style={{ gap: 10 }}>
              <Check ok={!!passedRun}>{passedRun ? `Sandbox tests passed (run ${passedRun.number}, ${passedRun.results.length} tests)` : 'Sandbox tests must pass on the current code'}</Check>
              <Check ok={integ.versions.at(-1).validation.passed}>Code checks: no secrets, one allowed host, read-only</Check>
              <Check ok={!!sbCurrent}>Current code deployed to the sandbox</Check>
              <Check ok={integ.secrets.production}>Production token stored {integ.secrets.production ? <>at <span className="mono">vault://{id}/production</span></> : '(an approver adds it)'}</Check>
              <Check ok>Code frozen as version {integ.current_version} · hash <span className="mono">{integ.current_hash?.slice(0, 7)}</span></Check>
            </div>

            {appr.note && appr.status !== 'requested' && !prod && <p className="small muted">{appr.note}{appr.comment ? `: ${appr.comment}` : ''}</p>}

            {/* Builder: request */}
            {!prod && appr.status !== 'requested' && perms.has('approval:request') && (
              <>
                <div className="row" style={{ gap: 14 }}>
                  <div className="stack" style={{ gap: 6, flex: '1 1 200px' }}>
                    <label htmlFor="appr" className="lbl">Approver</label>
                    <select id="appr" className="field" value={approver} onChange={(e) => setApprover(e.target.value)}>
                      {approverUsers.map((u) => <option key={u.id} value={u.id}>{u.name} · {u.title}</option>)}
                    </select>
                  </div>
                  <div className="stack" style={{ gap: 6, flex: '1 1 200px' }}>
                    <label htmlFor="psched" className="lbl">Production schedule</label>
                    <select id="psched" className="field" value={schedule} onChange={(e) => setSchedule(e.target.value)}>{SCHEDULES.map((s) => <option key={s}>{s}</option>)}</select>
                  </div>
                </div>
                <div className="stack" style={{ gap: 6 }}>
                  <label htmlFor="note" className="lbl">Note to approver</label>
                  <textarea id="note" className="field" rows={2} value={note} onChange={(e) => setNote(e.target.value)} />
                </div>
                <div>
                  <Busy className="btn btn-p" busy={busy === 'req'} disabled={!sbCurrent}
                    onClick={() => act('req', () => api.requestApproval(id, { approver, schedule, note }))}>Request approval</Busy>
                </div>
              </>
            )}

            {/* Waiting */}
            {appr.status === 'requested' && (
              <div className="banner warn" style={{ display: 'block' }}>
                <strong className="small">Requested by {users.find((u) => u.id === appr.requested_by)?.name} · version {appr.version}</strong>
                <p className="small" style={{ marginTop: 4 }}>{appr.note}</p>
              </div>
            )}

            {/* Approver: decide */}
            {appr.status === 'requested' && perms.has('approval:decide') && !isRequester && (
              <div className="stack" style={{ gap: 12 }}>
                {!integ.secrets.production && (
                  <div className="stack" style={{ gap: 6 }}>
                    <label htmlFor="ptok" className="lbl">Production token (only approvers can add it)</label>
                    <div className="row" style={{ gap: 10 }}>
                      <input id="ptok" type="password" autoComplete="off" className="field" style={{ flex: '1 1 260px' }} value={prodToken} onChange={(e) => setProdToken(e.target.value)} placeholder="Paste the production API token" />
                      <Busy className="btn btn-s" busy={busy === 'ptok'} disabled={!prodToken}
                        onClick={() => act('ptok', async () => { await api.secret(id, 'production', prodToken); setProdToken('') })}>Save to vault</Busy>
                    </div>
                  </div>
                )}
                <div className="stack" style={{ gap: 6 }}>
                  <label htmlFor="cmt" className="lbl">Comment</label>
                  <input id="cmt" className="field" value={comment} onChange={(e) => setComment(e.target.value)} placeholder="Optional" />
                </div>
                <div className="row" style={{ gap: 10 }}>
                  <Busy className="btn btn-g" busy={busy === 'ok'} disabled={!integ.secrets.production}
                    onClick={() => act('ok', () => api.decideApproval(id, true, comment))}>Approve and deploy to production</Busy>
                  <Busy className="btn btn-d" busy={busy === 'no'} onClick={() => act('no', () => api.decideApproval(id, false, comment))}>Reject</Busy>
                </div>
              </div>
            )}
            {appr.status === 'requested' && isRequester && <p className="small muted">Switch to Sam Rao (Security admin) in the sidebar to review this request. You can't approve your own request.</p>}

            {prod && (
              <div className="row between">
                <p className="small muted">Live since {fmtTime(prod.at)}, {prod.schedule.toLowerCase()}.</p>
                {perms.has('deploy:rollback') && <Busy className="btn btn-d" busy={busy === 'rb'} onClick={() => act('rb', () => api.rollback(id))}>Roll back to sandbox</Busy>}
              </div>
            )}
            <p className="small muted" style={{ lineHeight: 1.5 }}>The person who requests can't approve. Any code change after approval cancels it and sends the integration back to the sandbox.</p>
          </section>
        </div>

        <aside className="stack" style={{ flex: '2 1 300px' }}>
          <section className="card stack" style={{ padding: 20, gap: 10 }}>
            <h3>Production will be allowed to</h3>
            {allowedEndpoints.map((e) => <Check key={e.path} ok><span className="mono small">GET {e.path}</span></Check>)}
            <h3 style={{ marginTop: 8 }}>Blocked</h3>
            <Check ok={false}>Create, change or delete anything</Check>
            <Check ok={false}>Contact any host but {integ.analysis.allowed_host}</Check>
            <Check ok={false}>Read other integrations' secrets</Check>
          </section>
          <section className="card stack" style={{ padding: 20, gap: 12 }}>
            <h3>Audit trail</h3>
            <div className="timeline stack" style={{ gap: 12 }}>
              {audit.slice(0, 12).map((e) => (
                <div key={e.id}><span>{e.action}</span><span className="muted">{users.find((u) => u.id === e.actor)?.name || e.actor} · {fmtTime(e.at)}</span></div>
              ))}
            </div>
          </section>
        </aside>
      </div>
    </>
  )
}
