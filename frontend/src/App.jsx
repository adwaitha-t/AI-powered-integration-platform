import { useEffect, useState } from 'react'
import { Route, Routes } from 'react-router-dom'
import { api, getUserId, setUserId } from './api'
import { Sidebar } from './components/ui'
import Dashboard from './pages/Dashboard'
import NewIntegration from './pages/NewIntegration'
import Generate from './pages/Generate'
import TestRun from './pages/TestRun'
import Deploy from './pages/Deploy'
import Audit from './pages/Audit'

export default function App() {
  const [users, setUsers] = useState([])
  const [user, setUser] = useState(null)
  const [health, setHealth] = useState(null)
  const [backendDown, setBackendDown] = useState(false)

  useEffect(() => {
    Promise.all([api.users(), api.me(), api.health()])
      .then(([u, m, h]) => {
        setUsers(u)
        setUser(m)
        setHealth(h)
      })
      .catch(() => setBackendDown(true))
  }, [])

  const switchUser = async (id) => {
    setUserId(id)
    setUser(await api.me())
  }

  return (
    <div className="layout">
      <Sidebar users={users} user={user} onUser={switchUser} health={health} />
      <main className="main" key={user?.id || getUserId()}>
        {backendDown ? (
          <div className="error">
            Can't reach the backend at http://localhost:8000. Start it with <span className="mono">uvicorn app.main:app --reload</span> in the backend folder (see the README).
          </div>
        ) : (
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/new" element={<NewIntegration user={user} />} />
            <Route path="/i/:id/code" element={<Generate user={user} health={health} />} />
            <Route path="/i/:id/test" element={<TestRun user={user} />} />
            <Route path="/i/:id/deploy" element={<Deploy user={user} users={users} />} />
            <Route path="/audit" element={<Audit />} />
          </Routes>
        )}
      </main>
    </div>
  )
}
