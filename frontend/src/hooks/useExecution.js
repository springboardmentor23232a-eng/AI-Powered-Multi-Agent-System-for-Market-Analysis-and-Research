import { useEffect, useReducer, useState } from 'react'
import { Execution } from '../api'

// The run mode ('request' | 'background' | null while unknown) and this tab's execute request for a task, if any.
export default function useExecution(taskId) {
  const [, rerender] = useReducer((n) => n + 1, 0)
  const [mode, setMode] = useState(null)
  useEffect(() => Execution.subscribe(rerender), [])
  useEffect(() => {
    let live = true
    Execution.mode()
      .then((m) => live && setMode(m))
      .catch(() => live && setMode(null))
    return () => {
      live = false
    }
  }, [])
  return { mode, run: Execution.get(taskId), runAgain: () => Execution.start(taskId, { force: true }) }
}
