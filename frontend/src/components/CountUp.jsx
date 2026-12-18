import { useEffect, useRef, useState } from 'react'

const reduced = () => typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

// Counts from the previous value to the new one; shows the final value at once when motion is reduced
export default function CountUp({ value, format = (v) => Math.round(v).toLocaleString(), duration = 700 }) {
  const [shown, setShown] = useState(reduced() ? value : 0)
  const from = useRef(0)
  useEffect(() => {
    if (value == null) return
    if (reduced()) { setShown(value); from.current = value; return }
    const start = performance.now(), a = from.current
    let raf
    const tick = (t) => {
      const k = Math.min(1, (t - start) / duration)
      const eased = 1 - Math.pow(1 - k, 3)
      setShown(a + (value - a) * eased)
      if (k < 1) raf = requestAnimationFrame(tick)
      else from.current = value
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [value, duration])
  if (value == null) return <>—</>
  return <span className="tnum">{format(shown)}</span>
}
