import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowDownToLine, ArrowLeft, ArrowRight, FileText, Plus } from 'lucide-react'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import { Badge, Button, Card, EmptyState, ErrorState, Select, Spinner } from '@/components/ui'
import { apiRequest } from '@/lib/api/client'
import { useAuth } from '@/lib/auth/AuthContext'
import { type Analysis, type Flight, type Report, useRecords } from './engineering'

const pageSize = 20
const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })
const statuses = {
  READY: { label: 'Ready', tone: 'success' },
  QUEUED: { label: 'Generating', tone: 'warning' },
  FAILED: { label: 'Failed', tone: 'danger' },
} as const

export function ReportsPage() {
  const { can } = useAuth()
  const client = useQueryClient()
  const [search, setSearch] = useSearchParams()
  const [page, setPage] = useState(0)
  const flightId = search.get('flight') ?? ''
  const analysisId = search.get('analysis') ?? ''
  const flights = useRecords<Flight>('/flights')
  const analyses = useRecords<Analysis>(
    '/analytics?parent=' + encodeURIComponent(flightId),
    !!flightId,
  )
  const listed = analyses.data?.find((item) => item.id === analysisId)
  const source = useQuery({
    queryKey: ['engineering', 'analysis', analysisId],
    queryFn: ({ signal }) =>
      apiRequest<Analysis>('/analytics/' + encodeURIComponent(analysisId), { signal }),
    enabled: !!analysisId && !!flightId && analyses.isSuccess && !listed,
  })
  const selected = analysisId
    ? (listed ?? (source.data?.flight_id === flightId ? source.data : undefined))
    : analyses.data?.[0]
  const history = useQuery({
    queryKey: ['engineering', 'report-history', flightId, page],
    queryFn: ({ signal }) =>
      apiRequest<Report[]>('/reports', {
        params: { parent: flightId, limit: pageSize + 1, offset: page * pageSize },
        signal,
      }),
    refetchInterval: (query) =>
      query.state.data?.some((report) => report.state === 'QUEUED') ? 2500 : false,
  })
  const create = useMutation({
    mutationFn: (analysisId: string) =>
      apiRequest<Report>('/reports', { method: 'POST', body: { analysis_id: analysisId } }),
    onSuccess: async (record) => {
      setPage(0)
      client.setQueryData<Report[]>(
        ['engineering', 'report-history', record.flight_id, 0],
        (previous) =>
          [record, ...(previous ?? []).filter((report) => report.id !== record.id)].slice(
            0,
            pageSize + 1,
          ),
      )
      await client.invalidateQueries({ queryKey: ['engineering', 'report-history'] })
    },
  })
  const download = useMutation({
    mutationFn: async ({ report, inputs = false }: { report: Report; inputs?: boolean }) => {
      const file = await apiRequest<Blob>('/reports/' + report.id + (inputs ? '/inputs' : '/pdf'), {
        responseType: 'blob',
      })
      const link = document.createElement('a')
      const name = (
        flights.data?.find((flight) => flight.id === report.flight_id)?.name ?? 'flight'
      )
        .replace(/[^a-z0-9_-]+/gi, '-')
        .slice(0, 65)
      const url = URL.createObjectURL(file)
      link.download = 'AeroTrace-' + name + '-' + report.id + (inputs ? '-inputs.json' : '.pdf')
      link.href = url
      link.click()
      setTimeout(() => URL.revokeObjectURL(url), 30_000)
    },
  })
  const error =
    flights.error ??
    analyses.error ??
    source.error ??
    history.error ??
    create.error ??
    download.error
  const rows = history.data?.slice(0, pageSize) ?? []
  const pending =
    page === 0 &&
    history.data?.some((row) => row.analysis_id === selected?.id && row.state === 'QUEUED')
  return (
    <div className="space-y-5">
      <header>
        <h1>Reports</h1>
        <p className="page-description">
          Generate flight evidence packs and retrieve archived PDFs.
        </p>
      </header>
      <Card>
        <div className="flex items-start gap-3">
          <span className="grid h-10 w-10 shrink-0 place-items-center rounded-lg bg-accent text-primary">
            <FileText size={19} aria-hidden="true" />
          </span>
          <div>
            <h2 className="font-semibold">Flight evidence pack</h2>
            <p className="page-description">
              Includes measurements, screening results, configuration records and linked quality
              evidence.
            </p>
          </div>
        </div>
        <div className="mt-5 grid items-end gap-3 sm:grid-cols-[1fr_1fr_auto]">
          <label className="block text-sm font-medium">
            Flight
            <Select
              className="mt-1.5"
              value={flightId}
              onChange={(event) => {
                const value = event.target.value
                setSearch(value ? { flight: value } : {})
                setPage(0)
                create.reset()
                download.reset()
              }}
            >
              <option value="">All flights</option>
              {flightId && !flights.data?.some((flight) => flight.id === flightId) && (
                <option value={flightId}>{flightId}</option>
              )}
              {flights.data?.map((flight) => (
                <option key={flight.id} value={flight.id}>
                  {flight.name}
                </option>
              ))}
            </Select>
          </label>
          <label className="block text-sm font-medium">
            Analysis
            <Select
              className="mt-1.5"
              value={selected?.id ?? ''}
              disabled={!selected && !analyses.data?.length}
              onChange={(event) => setSearch({ flight: flightId, analysis: event.target.value })}
            >
              {!selected && (
                <option value="">
                  {!flightId
                    ? 'Select a flight'
                    : analyses.isLoading || source.isLoading
                      ? 'Loading…'
                      : 'Select an available analysis'}
                </option>
              )}
              {selected && analysisId && !listed && (
                <option value={selected.id}>
                  {dateFormat.format(new Date(selected.created_at))} · {selected.id.slice(0, 8)}
                </option>
              )}
              {analyses.data?.map((item) => (
                <option key={item.id} value={item.id}>
                  {dateFormat.format(new Date(item.created_at))} · {item.id.slice(0, 8)}
                </option>
              ))}
            </Select>
          </label>
          {can('report:manage') && (
            <Button
              disabled={!selected || history.isLoading || create.isPending || pending}
              onClick={() => selected && create.mutate(selected.id)}
            >
              <Plus size={16} className="mr-1.5" aria-hidden="true" />
              {pending || create.isPending ? 'Generating…' : 'Generate PDF'}
            </Button>
          )}
        </div>
        {selected && (
          <Link
            className="mt-4 inline-flex items-center gap-1 text-sm font-medium text-primary"
            to={'/dashboard?analysis=' + selected.id}
          >
            Review source analysis <ArrowRight size={15} aria-hidden="true" />
          </Link>
        )}
      </Card>
      {error && <ErrorState error={error} />}
      <Card title="Generation history">
        <p className="sr-only" role="status">
          {rows.filter((item) => item.state === 'QUEUED').length} reports generating on this page
        </p>
        {history.isLoading && <Spinner label="Loading report history…" />}
        {history.isSuccess && !rows.length && (
          <EmptyState
            title="No reports on this page"
            description={
              page === 0
                ? 'Select a flight with a completed analysis to generate its evidence pack.'
                : undefined
            }
          />
        )}
        {!!rows.length && (
          <div className="overflow-x-auto rounded-lg border">
            <table className="data-table report-history">
              <thead>
                <tr>
                  <th scope="col">Report</th>
                  <th scope="col">Requested</th>
                  <th scope="col">Status</th>
                  <th scope="col">PDF</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((report) => {
                  const status = statuses[report.state as keyof typeof statuses]
                  return (
                    <tr key={report.id}>
                      <td>
                        <span className="font-medium">
                          {flights.data?.find((flight) => flight.id === report.flight_id)?.name ??
                            'Flight ' + report.flight_id.slice(0, 8)}
                        </span>
                        <p className="id-text mt-1 whitespace-nowrap" title={report.id}>
                          {report.id.slice(0, 8)} ·{' '}
                          <Link
                            className="text-primary underline-offset-2 hover:underline"
                            to={'/dashboard?analysis=' + report.analysis_id}
                          >
                            Analysis {report.analysis_id.slice(0, 8)}
                          </Link>
                        </p>
                      </td>
                      <td className="whitespace-nowrap" data-label="Requested">
                        {dateFormat.format(new Date(report.created_at))}
                      </td>
                      <td data-label="Status">
                        <Badge tone={status?.tone}>{status?.label ?? report.state}</Badge>
                        {report.generated_at && (
                          <p className="mt-1 text-xs text-muted-foreground">
                            Generated {dateFormat.format(new Date(report.generated_at))}
                          </p>
                        )}
                        {report.reason && (
                          <p className="mt-1 max-w-xs break-words text-xs text-muted-foreground">
                            {report.reason}
                          </p>
                        )}
                      </td>
                      <td>
                        {report.state === 'READY' && (
                          <Button
                            variant="secondary"
                            disabled={download.isPending}
                            onClick={() => download.mutate({ report })}
                          >
                            <ArrowDownToLine size={15} className="mr-1.5" aria-hidden="true" />
                            Download
                          </Button>
                        )}
                        {report.state === 'READY' && report.inputs_sha256 && (
                          <Button
                            variant="secondary"
                            disabled={download.isPending}
                            onClick={() => download.mutate({ report, inputs: true })}
                          >
                            Download frozen inputs
                          </Button>
                        )}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
        {(page > 0 || (history.data?.length ?? 0) > pageSize) && (
          <div className="mt-4 flex items-center justify-end gap-2">
            <Button
              variant="secondary"
              disabled={!page || history.isFetching}
              onClick={() => setPage(page - 1)}
              aria-label="Previous page"
            >
              <ArrowLeft size={16} />
            </Button>
            <span className="text-sm text-muted-foreground">Page {page + 1}</span>
            <Button
              variant="secondary"
              disabled={(history.data?.length ?? 0) <= pageSize || history.isFetching}
              onClick={() => setPage(page + 1)}
              aria-label="Next page"
            >
              <ArrowRight size={16} />
            </Button>
          </div>
        )}
      </Card>
    </div>
  )
}
