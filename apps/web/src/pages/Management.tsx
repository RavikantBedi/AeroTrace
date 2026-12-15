import { useState } from 'react'
import { Card, ErrorState, Input, Spinner } from '@/components/ui'
import { useRecords, type Entry, type Run, type Issue, type Report } from './engineering'

const labels = {
  flights: 'Flights per month',
  rate: 'Hourly cost',
  analysis: 'Manual analysis hours per flight',
  report: 'Manual reporting hours per flight',
  analysisReduction: 'Analysis time saved (%)',
  reportReduction: 'Reporting time saved (%)',
  failures: 'Repeat failures per month',
  reduction: 'Failures avoided (%)',
  retest: 'Retest cost per failure',
  rework: 'Rework cost per failure',
  scrap: 'Scrap cost per failure',
  delay: 'Delay cost per failure',
}

function Estimate() {
  const [values, setValues] = useState<Record<string, number>>({})
  const labor = values.rate * values.flights
  const incidents = values.failures * (values.retest + values.rework + values.scrap + values.delay)
  const baseline = labor * (values.analysis + values.report) + incidents
  const saving =
    (labor * (values.analysis * values.analysisReduction + values.report * values.reportReduction) +
      incidents * values.reduction) /
    100
  const format = (value: number) => value.toLocaleString(undefined, { maximumFractionDigits: 2 })
  return (
    <Card title="Savings calculator">
      <p className="mb-4 text-xs uppercase text-warning">Estimate — not actual company data</p>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {Object.entries(labels).map(([key, title]) => (
          <label key={key} className="text-xs text-muted-foreground">
            {title}
            <Input
              type="number"
              step="any"
              min={0}
              max={title.includes('%') ? 100 : undefined}
              onChange={(e) => {
                const n = e.currentTarget
                setValues({ ...values, [key]: n.validity.valid ? n.valueAsNumber : NaN })
              }}
            />
          </label>
        ))}
      </div>
      <p className="mt-4" role="status">
        {Number.isFinite(saving)
          ? 'Monthly baseline ' +
            format(baseline) +
            ' · Estimated monthly savings ' +
            format(saving) +
            ' · Estimated annual savings ' +
            format(saving * 12)
          : 'Enter each value in the same currency. Use zero for costs that do not apply.'}
      </p>
    </Card>
  )
}

interface Order extends Entry {
  balanced: boolean
  history: { result: string }[]
}
interface Simulation extends Entry {
  regression: boolean
}
interface TimedReport extends Report {
  seconds: number
}
interface TimedAnalysis extends Entry {
  processing_seconds?: number
}

export function Management() {
  const runs = useRecords<Run>('/test-campaigns?kind=run')
  const issues = useRecords<Issue>('/issues')
  const orders = useRecords<Order>('/production')
  const reports = useRecords<TimedReport>('/reports')
  const simulations = useRecords<Simulation>('/simulator')
  const analyses = useRecords<TimedAnalysis>('/analytics')
  const queries = [runs, issues, orders, reports, simulations, analyses]
  const error = queries.find((q) => q.isError)?.error
  if (error) return <ErrorState error={error} />
  if (queries.some((q) => q.isLoading)) return <Spinner />
  const approved = runs.data?.filter((r) => r.state === 'APPROVED') ?? []
  const rate = (n: number, total: number) => (total ? ((n * 100) / total).toFixed(1) + '%' : '—')
  const mean = (values: number[]) =>
    values.length ? (values.reduce((a, b) => a + b, 0) / values.length).toFixed(3) + ' s' : '—'
  const build = orders.data ?? []
  const closed = (issues.data ?? []).filter((i) => i.state === 'CLOSED' && i.category === 'NCR')
  const metrics = [
    [
      'Approved test pass rate',
      rate(approved.filter((r) => r.result === 'PASS').length, approved.length),
    ],
    [
      'Open high severity',
      issues.data?.filter((i) => i.severity === 'HIGH' && !['CLOSED', 'REJECTED'].includes(i.state))
        .length,
    ],
    [
      'Mean analysis time',
      mean(
        (analyses.data ?? []).flatMap((a) =>
          a.processing_seconds == null ? [] : [a.processing_seconds],
        ),
      ),
    ],
    [
      'Mean PDF generation',
      mean((reports.data ?? []).filter((r) => r.state === 'READY').map((r) => r.seconds)),
    ],
    [
      'Mean NCR closure',
      mean(
        closed.map(
          (i) => (Date.parse(i.history[i.history.length - 1].at) - Date.parse(i.created_at)) / 1000,
        ),
      ),
    ],
    ['Simulation regressions', simulations.data?.filter((s) => s.regression).length],
    ['Inventory mismatches', build.filter((o) => !o.balanced).length],
    [
      'Rework rate',
      rate(build.filter((o) => o.history.some((h) => h.result === 'REWORK')).length, build.length),
    ],
  ]
  return (
    <>
      <Card title="Engineering outcomes · latest 100 records per category">
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {metrics.map(([title, value]) => (
            <div key={title} className="rounded-md border p-3">
              <p className="text-xs text-muted-foreground">{title}</p>
              <strong className="text-xl">{value}</strong>
            </div>
          ))}
        </div>
      </Card>
      <Estimate />
    </>
  )
}
