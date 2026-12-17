import { useState } from 'react'
import { api } from '../api'
import Diff from './Diff'
import { Busy, ErrorBox } from './ui'

// Human approval step for any AI-proposed code change (fix after failed tests, or a requested edit).
export default function PendingChange({ integ, onChange }) {
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const fix = integ.pending_fix
  if (!fix) return null
  const current = integ.versions[integ.versions.length - 1].files

  const decide = async (apply) => {
    setBusy(apply ? 'apply' : 'discard')
    setError('')
    try {
      onChange(await api.fixDecision(integ.id, apply))
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy('')
    }
  }

  return (
    <section className="card pad stack" style={{ borderColor: '#FDE68A' }} aria-labelledby="fix-h">
      <div className="row between">
        <h2 id="fix-h">{fix.kind === 'fix' ? `AI fix for sandbox run ${fix.run}` : 'AI change you asked for'} · needs your review</h2>
        <span className="pill amber">Not applied yet</span>
      </div>
      <p style={{ fontSize: 14, lineHeight: 1.55 }}>{fix.explanation}</p>
      {Object.entries(fix.files).map(([name, code]) => (
        <Diff key={name} name={name} before={current[name] || ''} after={code} />
      ))}
      <ErrorBox error={error} />
      <div className="row" style={{ gap: 10 }}>
        <Busy className="btn btn-g" busy={busy === 'apply'} onClick={() => decide(true)}>Approve change</Busy>
        <Busy className="btn btn-s" busy={busy === 'discard'} onClick={() => decide(false)}>Reject</Busy>
      </div>
      <p className="small muted">Approving creates a new code version. It runs the automatic checks again and must pass the sandbox tests before it can be deployed.</p>
    </section>
  )
}
