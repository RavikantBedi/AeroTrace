import { useState, type ReactNode } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router-dom'
import { ArrowRight, FileText, Clock, TriangleAlert, Battery, Wind, RefreshCw } from 'lucide-react'
import { Badge, Button, Card, ErrorState, Input, Select, Spinner } from '@/components/ui'
import { apiRequest } from '@/lib/api/client'
import { fetchVehicles, fetchSnapshots, fetchBoms, fetchParts } from '@/lib/api/endpoints'
import { useAuth } from '@/lib/auth/AuthContext'
import { FlightChart } from './FlightChart'
import {
  label,
  pretty,
  sections,
  useRecords,
  type Analysis,
  type Entry,
  type Flight,
  type Issue,
  type Log,
  type Run,
  type Sample,
} from './engineering'
import './engineering.css'

type Values = Record<string, string>
type Field = [string, string, (string | string[][])?, boolean?]
interface Order extends Entry {
  balanced: boolean
  differences: Record<string, unknown>
  parts: { lot_id: string | null }[]
  due: string
}
interface Simulation extends Entry {
  mode: string
  actual: number
  expected_max: number
  regression: boolean
  firmware: string
  baseline: number | null
}
interface Answer extends Entry {
  question: string
  answer: string
  citations: { source: string; text: string }[]
}
interface Usage {
  cycles: number
  hours: number
  review: boolean
  flights: Flight[]
  unmeasured: number
}

function options(rows: Entry[], display: (item: Entry) => string = label) {
  return rows.map((r) => [r.id, display(r)])
}
function names(...values: string[]) {
  return values.map((v) => [v, v])
}
function split(value: string) {
  return value
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean)
}

function Action({
  title,
  fields,
  submit,
  caption,
  disabled = false,
}: {
  title: string
  fields: Field[]
  submit: (v: Values, file?: File) => Promise<unknown>
  caption?: string
  disabled?: boolean
}) {
  const [status, setStatus] = useState('')
  const [error, setError] = useState<unknown>(null)
  const client = useQueryClient()
  return (
    <Card title={title}>
      <form
        className="space-y-3"
        onChange={() => setStatus('')}
        onSubmit={async (e) => {
          e.preventDefault()
          const form = e.currentTarget
          const data = new FormData(form)
          const file = data.get('file')
          setError(null)
          setStatus('Saving…')
          try {
            const values = Object.fromEntries([...data].map(([k, v]) => [k, String(v).trim()]))
            await submit(values, file instanceof File ? file : undefined)
            form.reset()
            await client.invalidateQueries({ queryKey: ['engineering'] })
            setStatus('Saved')
          } catch (err) {
            setError(err)
            setStatus('')
          }
        }}
      >
        {fields.map(([key, text, kind, optional]) => (
          <label key={key} className="block text-xs text-muted-foreground">
            {text}
            {Array.isArray(kind) ? (
              <Select required={!optional} name={key} defaultValue="">
                <option value="" disabled={!optional}>
                  Select…
                </option>
                {kind.map(([id, name]) => (
                  <option key={id} value={id}>
                    {name}
                  </option>
                ))}
              </Select>
            ) : kind === 'textarea' || kind === 'route' ? (
              <textarea
                name={key}
                required={!optional}
                className="w-full rounded-md border bg-background p-2 text-sm"
                rows={3}
              />
            ) : (
              <Input
                type={kind ?? 'text'}
                name={key}
                required={!optional}
                step={kind === 'number' ? 'any' : undefined}
                accept={kind === 'file' ? '.bin,.ulg,.json,.csv' : undefined}
              />
            )}
          </label>
        ))}
        {error != null && <ErrorState error={error} />}
        <div className="flex items-center gap-3">
          <Button disabled={disabled || status === 'Saving…'}>{caption || title}</Button>
          <span role="status" className="text-xs text-success">
            {status}
          </span>
        </div>
      </form>
    </Card>
  )
}

const post = (path: string, body: unknown) => apiRequest<Entry>(path, { method: 'POST', body })

function Review({
  flights,
  analyses,
  issues,
}: {
  flights: Flight[]
  analyses: Analysis[]
  issues: Issue[]
}) {
  const [search, setSearch] = useSearchParams()
  const [comparison, setComparison] = useState(search.get('compare') || '')
  const requestedId = search.get('analysis') ?? ''
  const listedAnalysis = analyses.find((item) => item.id === requestedId)
  const analysisRecord = useQuery({
    queryKey: ['engineering', 'analysis', requestedId],
    queryFn: ({ signal }) =>
      apiRequest<Analysis>('/analytics/' + encodeURIComponent(requestedId), { signal }),
    enabled: !!requestedId && !listedAnalysis,
  })
  const selected =
    listedAnalysis ??
    analysisRecord.data ??
    analyses.find((a) => a.anomalies.length > 0) ??
    analyses[0]
  const listedFlight = flights.find((item) => item.id === selected?.flight_id)
  const flightRecord = useQuery({
    queryKey: ['engineering', 'flight', selected?.flight_id],
    queryFn: ({ signal }) => apiRequest<Flight>('/flights/' + selected!.flight_id, { signal }),
    enabled: !!selected && !listedFlight && !analysisRecord.isLoading,
  })
  const flight = listedFlight ?? flightRecord.data
  const other = analyses.find((a) => a.id === comparison)
  const baseline = useQuery({
    queryKey: ['engineering', 'baseline', selected?.id],
    queryFn: () => apiRequest<Record<string, Sample>>('/analytics/' + selected.id + '/baseline'),
    enabled: !!flight && !analysisRecord.isLoading && !analysisRecord.isError,
  })
  const recordError = analysisRecord.error ?? flightRecord.error
  if (recordError) return <ErrorState error={recordError} />
  if (analysisRecord.isLoading || flightRecord.isLoading)
    return <Spinner label="Loading source analysis…" />
  if (!selected || !flight)
    return (
      <Card title="Start a flight review">
        <Link to="/flights" className="text-primary">
          Record a flight and upload a log →
        </Link>
      </Card>
    )
  const metrics = selected.metrics
  const linkedIssues = issues.filter((issue) => issue.flight_id === flight.id)
  const cards = [
    ['Duration', 'duration', 's', Clock],
    ['Peak altitude', 'altitude_max', 'm', Wind],
    ['Minimum voltage', 'battery_min', 'V', Battery],
    ['Excursions', 'count', '', TriangleAlert],
  ] as const
  return (
    <>
      <div className="review-context">
        <div className="min-w-0">
          <p className="text-xs font-medium text-teal-100">Selected flight</p>
          <h2 className="review-title">{flight.name}</h2>
          <dl className="review-metadata">
            <div>
              <dt>Vehicle</dt>
              <dd>{flight.vehicle}</dd>
            </div>
            <div>
              <dt>Campaign</dt>
              <dd>{flight.campaign}</dd>
            </div>
            <div>
              <dt>Firmware</dt>
              <dd>{flight.firmware}</dd>
            </div>
          </dl>
        </div>
        <div className="review-actions">
          <label className="block text-xs font-medium text-slate-200">
            Flight analysis
            <Select
              className="mt-1.5 bg-white"
              value={selected.id}
              onChange={(event) => {
                setSearch({ analysis: event.target.value })
                setComparison('')
              }}
            >
              {!analyses.some((item) => item.id === selected.id) && (
                <option value={selected.id}>
                  {flight.name} · {selected.id.slice(0, 8)}
                </option>
              )}
              {analyses.map((analysis) => (
                <option key={analysis.id} value={analysis.id}>
                  {flights.find((item) => item.id === analysis.flight_id)?.name ?? 'Flight'} ·{' '}
                  {analysis.id.slice(0, 8)}
                </option>
              ))}
            </Select>
          </label>
          <Link
            className="review-report-link"
            to={'/reports?flight=' + flight.id + '&analysis=' + selected.id}
          >
            <FileText size={17} aria-hidden="true" /> Flight reports{' '}
            <ArrowRight size={15} aria-hidden="true" />
          </Link>
        </div>
      </div>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {cards.map(([name, key, unit, Icon]) => (
          <div className="panel" key={key}>
            <div className="flex items-center justify-between text-sm text-muted-foreground">
              {name}
              <span className="metric-icon">
                <Icon size={17} aria-hidden="true" />
              </span>
            </div>
            <div
              className={
                'mt-2 text-3xl font-semibold tabular-nums ' +
                (key === 'count' && selected.anomalies.length ? 'text-orange-700' : '')
              }
            >
              {key === 'count' ? selected.anomalies.length : (metrics[key] ?? '—')}{' '}
              <span className="text-sm font-normal text-muted-foreground">
                {metrics[key] != null && unit}
              </span>
            </div>
          </div>
        ))}
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2>Telemetry</h2>
        <label className="flex flex-wrap items-center gap-2 text-xs font-medium text-muted-foreground">
          Compare with
          <Select
            value={comparison}
            onChange={(event) => setComparison(event.target.value)}
            className="w-auto max-w-full sm:max-w-xs"
          >
            <option value="">No comparison flight</option>
            {analyses
              .filter((item) => item.id !== selected.id)
              .map((item) => (
                <option key={item.id} value={item.id}>
                  {flights.find((candidate) => candidate.id === item.flight_id)?.name ?? 'Flight'} ·{' '}
                  {item.id.slice(0, 8)}
                </option>
              ))}
          </Select>
        </label>
      </div>
      <FlightChart key={selected.id} analysis={selected} other={other} />
      <div className="grid gap-4 xl:grid-cols-[2fr_1fr]">
        <Card
          title="Excursion log"
          actions={
            <Link
              className="inline-flex items-center gap-2 text-xs text-primary"
              to={'/quality?flight=' + flight.id}
            >
              Review issues <ArrowRight size={14} />
            </Link>
          }
        >
          {selected.anomalies.length === 0 ? (
            <p>No excursions in available channels.</p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>Elapsed</th>
                  <th>Signal</th>
                  <th>Observed</th>
                  <th>Expected</th>
                  <th>Severity</th>
                </tr>
              </thead>
              <tbody>
                {selected.anomalies.map((a) => (
                  <tr key={a.id}>
                    <td>{a.timestamp}s</td>
                    <td className="capitalize">{pretty(a.metric)}</td>
                    <td>{a.observed_value}</td>
                    <td>
                      {a.expected_range[0] != null
                        ? '≥ ' + a.expected_range[0]
                        : '≤ ' + a.expected_range[1]}
                    </td>
                    <td>
                      <span
                        className={a.severity === 'HIGH' ? 'text-orange-700' : 'text-amber-800'}
                      >
                        {a.severity}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
        <Card title="Flight evidence">
          <p>
            {flight.mission} · {flight.operator}
          </p>
          <p className="my-3 break-all font-mono text-xs text-muted-foreground">
            Configuration SHA-256 · {flight.snapshot_hash}
          </p>
          {flight.as_tested_sha256 && (
            <p className="my-3 break-all font-mono text-xs text-muted-foreground">
              As-tested manifest SHA-256 · {flight.as_tested_sha256}
            </p>
          )}
          {flight.parts.map((p) => (
            <Link
              className="block text-primary"
              key={p.part_id}
              to={'/production?part=' + p.part_id}
            >
              {p.serial_number} ↗
            </Link>
          ))}
          {linkedIssues.map((i) => (
            <p key={i.id} className="mt-2">
              {i.name} <Badge>{i.state}</Badge>
            </p>
          ))}
        </Card>
      </div>
      <Card title="Flight comparison">
        {other && (
          <div className="mb-4 flex gap-6 rounded-lg border bg-background p-4">
            <span>
              Excursions{' '}
              <strong>
                {selected.anomalies.length} → {other.anomalies.length}
              </strong>
            </span>
            <span>
              Firmware {flight.firmware} → {flights.find((f) => f.id === other.flight_id)?.firmware}
            </span>
          </div>
        )}
        <table>
          <thead>
            <tr>
              <th>Metric</th>
              <th>Selected</th>
              <th>Vehicle median</th>
              <th>95th percentile</th>
              {other && (
                <>
                  <th>Comparison</th>
                  <th>Change</th>
                </>
              )}
            </tr>
          </thead>
          <tbody>
            {Object.entries(metrics).map(([key, value]) => (
              <tr key={key}>
                <td>{pretty(key)}</td>
                <td>{value}</td>
                <td>{baseline.data?.[key]?.median.toFixed(2)}</td>
                <td>{baseline.data?.[key]?.p95.toFixed(2)}</td>
                {other && (
                  <>
                    <td>{other.metrics[key] ?? '—'}</td>
                    <td>
                      {other.metrics[key] != null ? (other.metrics[key] - value).toFixed(2) : '—'}
                    </td>
                  </>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </>
  )
}

const descriptions: Record<string, string> = {
  dashboard: 'Review recorded measurements, excursions and linked flight evidence.',
  campaigns: 'Organize test plans, cases and execution records.',
  flights: 'Record flights and track telemetry uploads through processing.',
  quality: 'Follow investigations, corrective actions and verification.',
  production: 'Track orders, inspections and installed part history.',
  simulator: 'Review recorded simulator runs and regression results.',
  evidence: 'Search recorded engineering evidence and its source references.',
}

export function EngineeringPage({ section }: { section: string }) {
  const { can, user } = useAuth()
  const [params] = useSearchParams()
  const [vehicle, setVehicle] = useState('')
  const [part, setPart] = useState(params.get('part') || '')
  const [lot, setLot] = useState('')
  const dashboard = section === 'dashboard',
    tests = section === 'campaigns',
    logs = section === 'flights'
  const quality = section === 'quality',
    production = section === 'production',
    sim = section === 'simulator',
    ai = section === 'evidence'
  const flights = useRecords<Flight>('/flights', !sim && !production)
  const analyses = useRecords<Analysis>('/analytics', dashboard || quality)

  const issues = useRecords<Issue>('/issues', dashboard || quality)
  const campaigns = useRecords<Entry>('/test-campaigns', tests || logs)
  const plans = useRecords<Entry>('/test-campaigns?kind=plan', tests)
  const cases = useRecords<Entry>('/test-campaigns?kind=case', tests)
  const runs = useRecords<Run>('/test-campaigns?kind=run', tests || quality)
  const telemetry = useRecords<Log>('/telemetry', logs)
  const orders = useRecords<Order>('/production', production)
  const simulations = useRecords<Simulation>('/simulator', sim)
  const answers = useRecords<Answer>('/ai?kind=answer', ai)
  const vehicles = useQuery({
    queryKey: ['engineering', 'vehicles'],
    queryFn: () => fetchVehicles({ limit: 100 }),
    enabled: production || logs,
  })
  const parts = useQuery({
    queryKey: ['engineering', 'parts'],
    queryFn: () => fetchParts({ limit: 100 }),
    enabled: production,
  })
  const boms = useQuery({
    queryKey: ['engineering', 'boms'],
    queryFn: () => fetchBoms(),
    enabled: production,
  })
  const snapshots = useQuery({
    queryKey: ['engineering', 'snapshots', vehicle],
    queryFn: () => fetchSnapshots(vehicle),
    enabled: !!vehicle,
  })
  const usage = useQuery({
    queryKey: ['engineering', 'usage', part],
    queryFn: () => apiRequest<Usage>('/production/parts/' + part),
    enabled: production && !!part,
  })
  const units = useRecords<Order>('/production/lots/' + lot, production && !!lot)
  const client = useQueryClient()
  const queries = [
    flights,
    analyses,
    issues,
    campaigns,
    plans,
    cases,
    runs,
    telemetry,
    orders,
    simulations,
    answers,
    vehicles,
    parts,
    boms,
    snapshots,
    usage,
    units,
  ]
  const error = queries.find((q) => q.isError)?.error
  const flightOptions = options(flights.data ?? [])
  const vehicleOptions = vehicles.data?.items.map((v) => [v.id, v.serial_number]) ?? []
  const partOptions = parts.data?.items.map((p) => [p.id, p.serial_number]) ?? []
  const flightName = (id: string) => flights.data?.find((f) => f.id === id)?.name ?? id.slice(0, 8)
  const group = (content: ReactNode) => (
    <div className="grid items-start gap-4 lg:grid-cols-2 2xl:grid-cols-3">{content}</div>
  )
  const next: Record<string, string> = {
    OPEN: 'Start investigation',
    INVESTIGATING: 'Record root cause',
    ACTION_REQUIRED: 'Record implementation',
    RETEST_REQUIRED: 'Submit retest',
    VERIFICATION: 'Approve closure',
  }
  const checkOptions = (flights.data ?? [])
    .filter((f) => f.state !== 'COMPLETE')
    .map((f) => [f.id, f.name + ' · ' + (f.state === 'PLANNED' ? 'PRE' : 'POST')])
  const isPending = logs && telemetry.data?.some((r) => !['PARSED', 'FAILED'].includes(r.state))
  return (
    <div className="engineering space-y-5">
      <header className="flex items-center justify-between gap-3">
        <div>
          <h1>{sections[section]}</h1>
          <p className="page-description">{descriptions[section]}</p>
        </div>
        <Button
          variant="secondary"
          onClick={() => void client.invalidateQueries({ queryKey: ['engineering'] })}
        >
          <RefreshCw size={14} className="mr-1.5" aria-hidden="true" /> Refresh
        </Button>
      </header>
      {isPending && <Poll />}
      {error != null && <ErrorState error={error} />}
      {queries.some((q) => q.isLoading && q.fetchStatus === 'fetching') && <Spinner />}
      {dashboard && flights.data && analyses.data && (
        <Review flights={flights.data} analyses={analyses.data} issues={issues.data ?? []} />
      )}
      {tests && (
        <>
          {can('test:manage') &&
            group(
              <>
                <Action
                  title="Create campaign"
                  fields={[
                    ['name', 'Campaign'],
                    ['objective', 'Objective'],
                  ]}
                  submit={(v) => post('/test-campaigns', v)}
                />
                <Action
                  title="Create plan"
                  fields={[
                    ['campaign_id', 'Campaign', options(campaigns.data ?? [])],
                    ['name', 'Plan'],
                  ]}
                  submit={(v) => post('/test-campaigns/plans', v)}
                />
                <Action
                  title="Create case"
                  fields={[
                    ['plan_id', 'Plan', options(plans.data ?? [])],
                    ['name', 'Test case'],
                    ['criteria', 'Acceptance criteria'],
                    ['segment_start', 'Telemetry segment start (s)', 'number', true],
                    ['segment_end', 'Telemetry segment end (s)', 'number', true],
                    ['minimum_samples', 'Minimum samples per channel', 'number', true],
                    ['maximum_gap', 'Maximum sample gap (s)', 'number', true],
                    ['required_channels', 'Required channels, comma separated', 'text', true],
                    ['limits', 'Measurement limits: channel, minimum, maximum (one line each)', 'textarea', true],
                  ]}
                  submit={({ plan_id, name, criteria, ...coverage }) =>
                    post('/test-campaigns/cases', {
                      plan_id, name, criteria,
                      ...(Object.values(coverage).some(Boolean) && {
                        telemetry_criteria: {
                          segment_start: coverage.segment_start || null,
                          segment_end: coverage.segment_end || null,
                          minimum_samples: coverage.minimum_samples || null,
                          maximum_gap: coverage.maximum_gap || null,
                          required_channels: split(coverage.required_channels),
                          limits: Object.fromEntries(
                            (coverage.limits || '').split('\n').filter((line) => line.trim()).map((line) => {
                              const [channel, minimum, maximum] = line.split(',').map((field) => field.trim())
                              return [channel, { minimum: minimum || null, maximum: maximum || null }]
                            }),
                          ),
                        },
                      }),
                    })
                  }
                />
                <Action
                  title="Record test run"
                  fields={[
                    ['case_id', 'Case', options(cases.data ?? [])],
                    ['flight_id', 'Flight', flightOptions],
                    ['result', 'Outcome', names('PASS', 'FAIL', 'WAIVER')],
                    ['evidence', 'Evidence (telemetry log ID for CAPA retests)'],
                  ]}
                  submit={(v) => post('/test-campaigns/runs', v)}
                />
              </>,
            )}
          <Card title="Campaigns">
            {campaigns.data?.map((c) => (
              <p key={c.id}>{c.name}</p>
            ))}
          </Card>
          <Card title="Test results">
            {runs.data?.map((r) => (
              <div key={r.id} className="border-t py-3">
                {flightName(r.flight_id)} · {cases.data?.find((c) => c.id === r.case_id)?.name} ·{' '}
                {r.result} <Badge>{r.state}</Badge>
                {r.telemetry_acceptance?.measured_outcome && (
                  <p>Measured result: {pretty(r.telemetry_acceptance.measured_outcome.status)}</p>
                )}
                <p>{r.evidence}</p>
                {r.state === 'PENDING' && r.actor === user?.user_id && (
                  <p className="text-muted-foreground">Waiting for a separate reviewer.</p>
                )}
                {r.state === 'PENDING' && r.actor !== user?.user_id && can('engineering:approve') && (
                  <Action
                    title="Approve run"
                    fields={[['reason', 'Review notes']]}
                    submit={(v) => post('/test-campaigns/runs/' + r.id + '/approve', v)}
                  />
                )}
              </div>
            ))}
          </Card>
        </>
      )}
      {logs && (
        <>
          {group(
            <>
              {can('flight:manage') && (
                <div className="space-y-3">
                  <label>
                    Vehicle
                    <Select value={vehicle} onChange={(e) => setVehicle(e.target.value)}>
                      <option value="">Choose vehicle</option>
                      {vehicleOptions.map(([id, name]) => (
                        <option value={id} key={id}>
                          {name}
                        </option>
                      ))}
                    </Select>
                  </label>
                  <Action
                    title="Create flight"
                    fields={[
                      ['name', 'Flight reference'],
                      ['campaign_id', 'Campaign', options(campaigns.data ?? [])],
                      [
                        'snapshot_id',
                        'Frozen configuration',
                        snapshots.data?.map((s) => [
                          s.id,
                          'Rev ' + s.revision_number + ' · ' + s.firmware_version,
                        ]) ?? [],
                      ],
                      ['operator', 'Operator'],
                      ['mission', 'Mission'],
                      [
                        'route',
                        'Optional waypoints · seconds, latitude, longitude, altitude per line',
                        'route',
                        true,
                      ],
                    ]}
                    submit={({ route, ...v }) =>
                      post('/flights', { ...v, waypoints: waypoints(route) })
                    }
                  />
                </div>
              )}
              {can('flight:manage') && (
                <Action
                  title="Record checklist"
                  fields={[
                    ['id', 'Flight and next stage', checkOptions],
                    ['items', 'Completed checks, comma separated'],
                  ]}
                  submit={(v) =>
                    post('/flights/' + v.id + '/checklist', {
                      phase:
                        flights.data?.find((f) => f.id === v.id)?.state === 'PLANNED'
                          ? 'PRE'
                          : 'POST',
                      items: split(v.items),
                    })
                  }
                />
              )}
              {can('telemetry:manage') && (
                <Action
                  title="Upload log"
                  fields={[
                    [
                      'flight',
                      'Flight',
                      options(flights.data?.filter((f) => f.state !== 'PLANNED') ?? []),
                    ],
                    ['file', 'CSV, JSON, BIN or ULG · 8 MiB maximum', 'file'],
                  ]}
                  submit={(v, file) =>
                    post(
                      '/telemetry?flight_id=' +
                        v.flight +
                        '&filename=' +
                        encodeURIComponent(file!.name),
                      file,
                    )
                  }
                />
              )}
            </>,
          )}
          <Card title="Processing history">
            {telemetry.data?.map((t) => (
              <div key={t.id} className="flex flex-wrap justify-between gap-2 border-t py-3">
                <span>
                  {flightName(t.flight_id)} · {t.format.toUpperCase()} · {t.sha256.slice(0, 12)}
                  <code className="block select-all">Log ID · {t.id}</code>
                </span>
                <span>
                  {t.count ?? t.reason} <Badge>{t.state}</Badge>
                </span>
              </div>
            ))}
          </Card>
          <Card title="Flight register">
            {flights.data?.map((f) => (
              <p key={f.id}>
                {f.name} · {f.vehicle} · {f.mission} · {f.state}
              </p>
            ))}
          </Card>
        </>
      )}
      {quality && (
        <>
          {can('issue:manage') && (
            <Action
              title="Open issue"
              fields={[
                [
                  'anomaly_id',
                  'Excursion',
                  (analyses.data ?? [])
                    .filter((a) => !params.get('flight') || params.get('flight') === a.flight_id)
                    .flatMap((a) =>
                      a.anomalies.map((x) => [
                        x.id,
                        flightName(a.flight_id) + ' · ' + x.metric + ' at ' + x.timestamp + 's',
                      ]),
                    ),
                ],
                ['name', 'Summary'],
                ['category', 'Type', names('ISSUE', 'NCR', 'CAPA')],
                [
                  'run_id',
                  'Related run (optional)',
                  (runs.data ?? []).map((r) => [r.id, flightName(r.flight_id) + ' · ' + r.result]),
                  true,
                ],
                [
                  'part_id',
                  'Related part (optional)',
                  [
                    ...new Map(
                      (flights.data ?? []).flatMap((f) =>
                        f.parts.map((p) => [p.part_id, p.serial_number] as const),
                      ),
                    ).entries(),
                  ],
                  true,
                ],
              ]}
              submit={(v) =>
                post('/issues', { ...v, run_id: v.run_id || null, part_id: v.part_id || null })
              }
            />
          )}
          {issues.data?.map((i) => (
            <Card key={i.id} title={i.category + ' · ' + i.name} actions={<Badge>{i.state}</Badge>}>
              <p>
                {flightName(i.flight_id)} · {i.severity}
              </p>
              {i.comparison && (
                <Link
                  className="text-primary"
                  to={
                    '/dashboard?analysis=' + i.comparison.before + '&compare=' + i.comparison.after
                  }
                >
                  View retest comparison →
                </Link>
              )}
              {i.history.map((h) => (
                <p key={h.at} className="border-t py-2">
                  <span className="text-muted-foreground">{h.state} · </span>
                  {h.evidence}
                </p>
              ))}
              {i.comparison && <p>Excursions {i.comparison.anomalies.join(' → ')}</p>}
              {i.state === 'CLOSED' && i.closure_verification?.version !== 2 && <Badge>Evidence review required</Badge>}
              {i.state === 'VERIFICATION' &&
                (i.opened_by === user?.user_id || i.history.some((entry) => entry.by === user?.user_id)) && (
                <p className="text-muted-foreground">Waiting for a separate reviewer.</p>
              )}
              {next[i.state] &&
                (i.state !== 'VERIFICATION' ||
                  (i.opened_by !== user?.user_id && !i.history.some((entry) => entry.by === user?.user_id))) &&
                can(i.state === 'VERIFICATION' ? 'engineering:approve' : 'issue:manage') && (
                  <Action
                    key={i.state}
                    title={next[i.state]}
                    fields={[
                      ['evidence', next[i.state]],
                      ...stageFields(i.state, runs.data ?? [], flightName),
                    ]}
                    submit={(v) =>
                      post(
                        '/issues/' + i.id + (i.state === 'VERIFICATION' ? '/approve' : '/advance'),
                        { ...v, revision: i.revision },
                      )
                    }
                  />
                )}
            </Card>
          ))}
        </>
      )}
      {production && (
        <>
          {can('production:manage') &&
            group(
              <>
                <Action
                  title="Create order"
                  fields={[
                    ['name', 'Order'],
                    ['work_order', 'Work order'],
                    ['due', 'Due date', 'date'],
                    ['vehicle_id', 'Vehicle', vehicleOptions],
                    [
                      'bom_id',
                      'Released BOM',
                      boms.data?.items
                        .filter((b) => b.status === 'RELEASED')
                        .map((b) => [b.id, b.revision_code + ' · ' + b.id.slice(0, 8)]) ?? [],
                    ],
                    ['issued', 'Issued serials, comma separated'],
                  ]}
                  submit={(v) => post('/production', { ...v, issued: split(v.issued) })}
                />
                <Action
                  title="Record inspection"
                  fields={[
                    ['part_id', 'Part', partOptions],
                    ['action', 'Action', names('INSPECTION', 'MAINTENANCE', 'FAILURE')],
                    ['evidence', 'Evidence'],
                    ['hours_limit', 'Review after hours', 'number'],
                    ['cycles_limit', 'Review after cycles', 'number'],
                  ]}
                  submit={(v) => post('/production/inspections', v)}
                />
              </>,
            )}
          <Card title="Part history">
            <Select
              aria-label="Part history"
              value={part}
              onChange={(e) => setPart(e.target.value)}
            >
              <option value="">Select serial</option>
              {partOptions.map(([id, name]) => (
                <option value={id} key={id}>
                  {name}
                </option>
              ))}
            </Select>
            {usage.data && (
              <p>
                {usage.data.hours.toFixed(2)} h · {usage.data.cycles} cycles ·{' '}
                {usage.data.unmeasured} unmeasured ·{' '}
                {usage.data.flights.map((f) => f.name).join(', ')}{' '}
                {usage.data.review && <Badge>Human review due</Badge>}
              </p>
            )}
          </Card>
          {lot && (
            <Card title="Orders using this lot">{units.data?.map((o) => o.name).join(', ')}</Card>
          )}
          {orders.data?.map((o) => (
            <Card
              key={o.id}
              title={o.name + ' · ' + o.state}
              actions={<Badge>{o.balanced ? 'Matched' : 'Reconcile'}</Badge>}
            >
              <p>Due {o.due}</p>
              {Object.entries(o.differences)
                .filter(([, v]) => v === true || (v && Object.keys(v).length))
                .map(([k, v]) => (
                  <p key={k}>
                    {pretty(k)} · {JSON.stringify(v)}
                  </p>
                ))}
              {[...new Set(o.parts.map((p) => p.lot_id))].map(
                (id) =>
                  id && (
                    <Button key={id} variant="ghost" onClick={() => setLot(id)}>
                      Trace lot {id.slice(0, 8)}
                    </Button>
                  ),
              )}
              {!['READY', 'SCRAP'].includes(o.state) && can('production:manage') && (
                <Action
                  title="Record checkpoint"
                  fields={[
                    ['result', 'Result', names('QC', 'DEFECT', 'REWORK', 'SCRAP', 'READY')],
                    ['evidence', 'Evidence'],
                  ]}
                  submit={(v) =>
                    post('/production/' + o.id + '/check', { ...v, revision: o.revision })
                  }
                />
              )}
            </Card>
          ))}
        </>
      )}
      {sim && (
        <>
          {can('simulator:manage') &&
            group(
              ['MOCK', 'SITL_IMPORT'].map((mode) => (
                <Action
                  key={mode}
                  title={mode === 'MOCK' ? 'Run mock regression' : 'Import recorded SITL results'}
                  fields={[
                    ['name', 'Scenario'],
                    ['version', 'Scenario version'],
                    ['model', 'Vehicle model'],
                    ['mission', 'Mission'],
                    ['firmware', 'Firmware'],
                    ['expected_max', 'Maximum expected error (m)', 'number'],
                    ...measurementFields(mode),
                  ]}
                  submit={(v) =>
                    post('/simulator', {
                      ...v,
                      mode,
                      measurements: split(v.measurements || '').map(Number),
                    })
                  }
                />
              )),
            )}
          <Card title="Simulation results">
            {simulations.data?.map((s) => (
              <p className="border-t py-3" key={s.id}>
                {s.name} · {s.mode} · {s.firmware} · {s.baseline ?? '—'} → {s.actual} m · limit{' '}
                {s.expected_max} m <Badge>{s.state}</Badge>{' '}
                {s.regression && <span className="text-warning">Regression</span>}
              </p>
            ))}
          </Card>
        </>
      )}
      {ai && (
        <>
          {group(
            <>
              <Action
                title="Ask about a flight"
                fields={[
                  ['flight_id', 'Flight', flightOptions],
                  ['question', 'Question', 'textarea'],
                ]}
                submit={(v) => post('/ai/ask', v)}
              />
              {can('ai:manage') && (
                <Action
                  title="Index document"
                  fields={[
                    ['name', 'Document title'],
                    ['flight_id', 'Flight', flightOptions],
                    ['content', 'Synthetic text', 'textarea'],
                  ]}
                  submit={(v) => post('/ai/documents', v)}
                />
              )}
            </>,
          )}
          {answers.data?.map((a) => (
            <Card title={a.question} key={a.id}>
              <p>{a.answer}</p>
              <details className="mt-3">
                <summary>Evidence · {a.citations.length}</summary>
                {a.citations.map((c) => (
                  <p className="border-t py-2" key={c.source}>
                    {c.text}
                    <br />
                    <code>{c.source}</code>
                  </p>
                ))}
              </details>
            </Card>
          ))}
        </>
      )}
    </div>
  )
}

function waypoints(value: string) {
  if (!value) return []
  return value.split('\n').map((line) => {
    const values = split(line).map(Number)
    if (values.length !== 4 || values.some((v) => !Number.isFinite(v)))
      throw new Error('Enter four numbers per waypoint')
    const [seconds, lat, lon, altitude] = values
    return { seconds, lat, lon, altitude }
  })
}

function measurementFields(mode: string): Field[] {
  return mode === 'MOCK' ? [] : [['measurements', 'Position errors in metres, comma separated']]
}
function stageFields(state: string, runs: Run[], name: (id: string) => string): Field[] {
  if (state === 'ACTION_REQUIRED') return [['preventive', 'Preventive action']]
  if (state === 'RETEST_REQUIRED')
    return [
      [
        'retest_run_id',
        'Approved passing retest',
        runs
          .filter((r) => r.state === 'APPROVED' && r.result === 'PASS')
          .map((r) => [r.id, name(r.flight_id) + ' · ' + r.evidence]),
      ],
    ]
  return []
}

function Poll() {
  useRecords('/telemetry', true, 2500)
  return <p role="status">Processing evidence…</p>
}
