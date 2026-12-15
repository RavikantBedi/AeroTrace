import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import { useEffect, useRef, useState } from 'react'
import { Select } from '@/components/ui'
import type { Analysis, Sample } from './engineering'
import { pretty } from './engineering'

function Track({ points }: { points: Sample[] }) {
  const ref = useRef<HTMLDivElement>(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    let disposed = false
    let cleanup = () => {}
    const coords = points
      .filter((p) => p.lon != null && p.lat != null)
      .map((p) => [p.lon, p.lat] as [number, number])
    if (coords.length < 2) return
    void Promise.all([import('maplibre-gl'), import('maplibre-gl/dist/maplibre-gl.css')])
      .then(([lib]) => {
        if (disposed || !ref.current) return
        lib.setWorkerUrl(workerUrl)
        const map = new lib.Map({
          container: ref.current,
          style: { version: 8, sources: {}, layers: [] },
          attributionControl: false,
          interactive: false,
          canvasContextAttributes: { preserveDrawingBuffer: true },
        })
        cleanup = () => map.remove()
        map.on('load', () => {
          map.addSource('track', {
            type: 'geojson',
            data: {
              type: 'Feature',
              properties: {},
              geometry: { type: 'LineString', coordinates: coords },
            },
          })
          map.addLayer({
            id: 'path',
            type: 'line',
            source: 'track',
            paint: { 'line-color': '#46dfc4', 'line-width': 3 },
          })
          const bounds = new lib.LngLatBounds(coords[0], coords[0])
          coords.forEach((c) => bounds.extend(c))
          map.fitBounds(bounds, { padding: 32, duration: 0, maxZoom: 19 })
          new lib.Marker({ color: '#3bcbe7', scale: 0.65 }).setLngLat(coords[0]).addTo(map)
        })
      })
      .catch(() => setFailed(true))
    return () => {
      disposed = true
      cleanup()
    }
  }, [points])
  return (
    <div className="track relative h-52 overflow-hidden rounded-lg" ref={ref}>
      {failed && <p>Map rendering unavailable</p>}
      <span className="absolute right-3 top-3 z-10 text-xs text-slate-200">N ↑</span>
    </div>
  )
}

export function FlightChart({ analysis, other }: { analysis: Analysis; other?: Analysis }) {
  const [channel, setChannel] = useState('')
  const [cursor, setCursor] = useState<number | null>(null)
  const points = analysis.timeline
  const keys = Object.keys(analysis.metrics)
    .filter((k) => k.endsWith('_mean'))
    .map((k) => k.slice(0, -5))
    .filter((k) => points.some((p) => p[k] != null))
  const metric = keys.includes(channel)
    ? channel
    : keys.includes('battery')
      ? 'battery'
      : keys[0] || 'lat'
  const series = points.filter((p) => p[metric] != null)
  const comparison = other?.timeline.filter((p) => p[metric] != null) ?? []
  const values = [...series, ...comparison].map((p) => p[metric])
  const low = Math.min(...values)
  const high = Math.max(...values)
  const start = points[0]?.seconds ?? 0
  const span = Math.max(analysis.metrics.duration, other?.metrics.duration ?? 0) || 1
  const x = (s: number) => (1000 * (s - start)) / span
  const y = (v: number) => 170 - (145 * (v - low)) / (high - low || 1)
  const line = series.map((p) => x(p.seconds) + ',' + y(p[metric])).join(' ')
  const overlay = comparison
    .map((p) => x(p.seconds - comparison[0].seconds + start) + ',' + y(p[metric]))
    .join(' ')
  const active = series[Math.min(cursor ?? series.length - 1, series.length - 1)]
  const hasTrack = points.some((p) => p.lat != null && p.lon != null)
  return (
    <div className={hasTrack ? 'grid gap-4 xl:grid-cols-[2fr_1fr]' : ''}>
      {active && (
        <section className="panel min-w-0">
          <div className="mb-4 flex items-center justify-between gap-3">
            <h2>Signal timeline</h2>
            <Select
              className="w-36 capitalize"
              aria-label="Measurement"
              value={metric}
              onChange={(e) => setChannel(e.target.value)}
            >
              {keys.map((k) => (
                <option key={k} value={k}>
                  {pretty(k)}
                </option>
              ))}
            </Select>
            <span className="font-mono text-sm text-primary">
              {active[metric].toFixed(2)} · {active.seconds.toFixed(1)} s
            </span>
          </div>
          <div className="flex gap-3">
            <div className="flex flex-col justify-between py-4 font-mono text-xs text-muted-foreground">
              <span>{high.toFixed(1)}</span>
              <span>{((high + low) / 2).toFixed(1)}</span>
              <span>{low.toFixed(1)}</span>
            </div>
            <svg
              className="h-48 w-full cursor-crosshair"
              viewBox="0 0 1000 190"
              preserveAspectRatio="none"
              role="img"
              aria-label={pretty(metric) + ' over time'}
              onPointerMove={(e) => {
                const r = e.currentTarget.getBoundingClientRect()
                const t = start + (span * (e.clientX - r.left)) / r.width
                const i = series.findIndex((p) => p.seconds >= t)
                setCursor(i < 0 ? null : i)
              }}
              onPointerLeave={() => setCursor(null)}
            >
              <defs>
                <linearGradient id="trace" x1="0" y1="0" x2="0" y2="1">
                  <stop stopColor="#0d9488" stopOpacity=".35" />
                  <stop offset="1" stopColor="#0d9488" stopOpacity=".01" />
                </linearGradient>
              </defs>
              {[25, 61, 98, 134, 170].map((v) => (
                <line
                  key={v}
                  x1="0"
                  x2="1000"
                  y1={v}
                  y2={v}
                  stroke="#d5dde5"
                  strokeDasharray="4 5"
                />
              ))}
              <polygon
                fill="url(#trace)"
                points={
                  x(series[0].seconds) +
                  ',185 ' +
                  line +
                  ' ' +
                  x(series[series.length - 1].seconds) +
                  ',185'
                }
              />
              {overlay && (
                <polyline
                  fill="none"
                  stroke="#7857a8"
                  strokeDasharray="6 4"
                  strokeWidth="2"
                  vectorEffect="non-scaling-stroke"
                  points={overlay}
                />
              )}
              <polyline
                fill="none"
                stroke="#087f75"
                strokeWidth="2.8"
                vectorEffect="non-scaling-stroke"
                points={line}
              />
              {analysis.anomalies
                .filter((a) => a.metric === metric)
                .map((a) => (
                  <line
                    key={a.id}
                    x1={x(a.timestamp)}
                    x2={x(a.timestamp)}
                    y1={5}
                    y2={184}
                    stroke="#c35b24"
                    strokeWidth="4"
                  />
                ))}
              <line
                x1={x(active.seconds)}
                x2={x(active.seconds)}
                y1={5}
                y2={184}
                stroke="#8391a3"
                strokeDasharray="6"
              />
            </svg>
          </div>
          {overlay && <p className="text-xs text-purple-700">Dashed line · comparison flight</p>}
          <div className="ml-10 flex justify-between font-mono text-xs text-muted-foreground">
            {[0, 0.25, 0.5, 0.75, 1].map((t) => (
              <span key={t}>{(start + t * span).toFixed(0)}s</span>
            ))}
          </div>
        </section>
      )}
      {hasTrack && (
        <section className="panel">
          <h2 className="mb-4">Ground track</h2>
          <Track points={points} />
          <p className="mt-2 text-xs text-muted-foreground">
            Recorded coordinates ·{' '}
            {analysis.plan.completion_pct == null
              ? 'No planned route'
              : analysis.plan.completion_pct + '% waypoints matched'}
          </p>
        </section>
      )}
    </div>
  )
}
