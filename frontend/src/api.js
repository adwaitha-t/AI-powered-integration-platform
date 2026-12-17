// Thin wrapper around the FastAPI backend. Vite proxies /api to http://localhost:8000.
const API_BASE_URL = import.meta.env.VITE_API_URL || '';
export function getUserId() {
  return localStorage.getItem('demoUser') || 'alex'
}

export function setUserId(id) {
  localStorage.setItem('demoUser', id)
}

async function request(method, path, body) {
  const res = await fetch(`${API_BASE_URL}/api${path}`, {
    method,
    headers: { 'Content-Type': 'application/json', 'X-Demo-User': getUserId() },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  let data = null
  try {
    data = await res.json()
  } catch {
    /* empty body */
  }
  if (!res.ok) {
    const detail = data?.detail
    const msg = typeof detail === 'string' ? detail : Array.isArray(detail) ? detail.map((d) => d.msg).join('; ') : `HTTP ${res.status}`
    throw new Error(msg)
  }
  return data
}

export const api = {
  health: () => request('GET', '/health'),
  me: () => request('GET', '/me'),
  users: () => request('GET', '/users'),
  list: () => request('GET', '/integrations'),
  get: (id) => request('GET', `/integrations/${id}`),
  create: (doc_url) => request('POST', '/integrations', { doc_url }),
  selections: (id, body) => request('PUT', `/integrations/${id}/selections`, body),
  secret: (id, environment, value) => request('POST', `/integrations/${id}/secrets`, { environment, value }),
  generate: (id) => request('POST', `/integrations/${id}/generate`),
  revise: (id, instruction) => request('POST', `/integrations/${id}/revise`, { instruction }),
  test: (id) => request('POST', `/integrations/${id}/test-runs`),
  fix: (id) => request('POST', `/integrations/${id}/fix`),
  fixDecision: (id, apply) => request('POST', `/integrations/${id}/fix/decision`, { apply }),
  deploySandbox: (id, schedule) => request('POST', `/integrations/${id}/deploy/sandbox`, { schedule }),
  requestApproval: (id, body) => request('POST', `/integrations/${id}/approval/request`, body),
  decideApproval: (id, approve, comment) => request('POST', `/integrations/${id}/approval/decision`, { approve, comment }),
  rollback: (id) => request('POST', `/integrations/${id}/rollback`),
  audit: (id) => request('GET', `/audit${id ? `?integration_id=${id}` : ''}`),
}
