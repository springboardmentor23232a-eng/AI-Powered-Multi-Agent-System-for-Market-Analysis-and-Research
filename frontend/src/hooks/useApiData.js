import { useEffect, useRef, useState } from 'react'

import { useApiErrorHandler } from '../auth/useApiErrorHandler'

// Loads data from the API whenever `key` changes and returns { data, error, loading }.
// Results are stored together with the key they belong to, so when the key changes
// (another stock, another period) old data is never shown for the new request.
// Pass key = null to skip loading.
export function useApiData(key, fetcher) {
  const handleError = useApiErrorHandler()
  const [state, setState] = useState({ key: null, data: null, error: '' })
  const fetcherRef = useRef(fetcher)

  useEffect(() => {
    fetcherRef.current = fetcher
  })

  useEffect(() => {
    if (key === null) return
    let cancelled = false
    fetcherRef
      .current()
      .then((data) => !cancelled && setState({ key, data, error: '' }))
      .catch((err) => !cancelled && setState({ key, data: null, error: handleError(err) }))
    return () => {
      cancelled = true
    }
  }, [key, handleError])

  if (key === null || state.key !== key) return { data: null, error: '', loading: key !== null }
  return { data: state.data, error: state.error, loading: false }
}
