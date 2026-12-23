import { useEffect, useState } from 'react'

import { api } from '../api/client'
import { useApiErrorHandler } from '../auth/useApiErrorHandler'

const POLL_MS = 1500
export const isActive = (task) => task?.status === 'pending' || task?.status === 'running'

// Loads a research task and asks again every 1.5 seconds until it has finished.
export function useResearchTask(token, taskId) {
  const handleError = useApiErrorHandler()
  const [state, setState] = useState({ taskId: null, task: null, error: '' })

  useEffect(() => {
    let cancelled = false
    let timer
    async function load() {
      try {
        const task = await api.getResearchTask(token, taskId)
        if (cancelled) return
        setState({ taskId, task, error: '' })
        if (isActive(task)) timer = setTimeout(load, POLL_MS)
      } catch (err) {
        if (cancelled) return
        const message = handleError(err)
        setState((old) => ({ taskId, task: old.taskId === taskId ? old.task : null, error: message }))
        // The server may be back in a moment; a 404 or 401 will not change.
        if (err.status === 0 || err.status >= 500) timer = setTimeout(load, POLL_MS * 2)
      }
    }
    load()
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [token, taskId, handleError])

  return state.taskId === taskId ? state : { task: null, error: '' }
}
