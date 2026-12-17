import { useEffect, useState } from 'react'
import { api } from '../api'
import { ErrorBox, fmtTime } from '../components/ui'

export default function Audit() {
  const [events, setEvents] = useState([])
  const [error, setError] = useState('')
  useEffect(() => { api.audit().then(setEvents).catch((e) => setError(e.message)) }, [])

  return (
    <>
      <div className="stack" style={{ gap: 6 }}>
        <h1>Audit log</h1>
        <p className="muted">Every action by a person or the AI, append-only.</p>
      </div>
      <ErrorBox error={error} />
      <section className="card" style={{ overflow: 'hidden' }}>
        <div className="tbl-wrap" style={{ borderTop: 0 }}>
          <table className="t">
            <thead><tr><th scope="col" style={{ width: '18%' }}>When</th><th scope="col" style={{ width: '14%' }}>Who</th><th scope="col" style={{ width: '40%' }}>What</th><th scope="col" style={{ width: '28%' }}>Detail</th></tr></thead>
            <tbody>
              {events.length === 0 && <tr><td colSpan={4} className="muted">No events yet.</td></tr>}
              {events.map((e) => (
                <tr key={e.id}><td className="small">{fmtTime(e.at)}</td><td>{e.actor}</td><th scope="row">{e.action}</th><td className="small muted" style={{ wordBreak: 'break-all' }}>{e.detail}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  )
}
