// Placeholder shapes with a fixed size, so nothing jumps when the data arrives
export function Skeleton({ className = 'h-4 w-full', style }) {
  return <span aria-hidden className={`skeleton block ${className}`} style={style} />
}

export function SkeletonRows({ rows = 4, className = 'h-10' }) {
  return (
    <div className="space-y-2" role="status" aria-label="Loading">
      {Array.from({ length: rows }, (_, i) => <Skeleton key={i} className={`${className} w-full`} />)}
    </div>
  )
}
