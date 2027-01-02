const BASE = (import.meta.env.VITE_API_URL || '').replace(/\/+$/, '')
export const token = {
  get: () => sessionStorage.getItem('token'),
  set: (t) => (t ? sessionStorage.setItem('token', t) : sessionStorage.removeItem('token')),
}
export async function api(path, { method = 'GET', body, blob } = {}) {
  const headers = { 'Content-Type': 'application/json' }
  if (token.get()) headers.Authorization = `Bearer ${token.get()}`
  const res = await fetch(BASE + path, { method, headers, body: body && JSON.stringify(body) })
  if (res.status === 401 && token.get()) { token.set(null); location.reload() }
  if (!res.ok) {
    const e = await res.json().catch(() => ({}))
    throw new Error(typeof e.detail === 'string' ? e.detail : `Request failed (${res.status})`)
  }
  if (res.status === 204) return null
  return blob ? res.blob() : res.json()
}
