import { useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import type { BomValidation } from '@shared'

import { Badge, Button, Card, EmptyState, ErrorState, Input, Select, Spinner } from '@/components/ui'
import {
  addBomLine,
  createBom,
  fetchBom,
  fetchBoms,
  fetchPartNumbers,
  releaseBom,
  validateBom,
} from '@/lib/api/endpoints'
import { useAuth } from '@/lib/auth/AuthContext'
import { queryKeys } from '@/lib/query/keys'

export function BomsPage(): JSX.Element {
  const { can } = useAuth()
  const canWrite = can('bom:write')
  const queryClient = useQueryClient()

  const [assemblyId, setAssemblyId] = useState('')
  const [revisionCode, setRevisionCode] = useState('A')
  const [selectedBom, setSelectedBom] = useState('')
  const [linePart, setLinePart] = useState('')
  const [linePosition, setLinePosition] = useState('M1')
  const [lineQty, setLineQty] = useState(1)
  const [validation, setValidation] = useState<BomValidation | null>(null)
  const [error, setError] = useState<unknown>(null)

  const catalog = useQuery({
    queryKey: queryKeys.partNumbers.list,
    queryFn: () => fetchPartNumbers({ limit: 100 }),
  })
  const boms = useQuery({ queryKey: queryKeys.boms.list, queryFn: () => fetchBoms({ limit: 100 }) })
  const detail = useQuery({
    queryKey: queryKeys.boms.detail(selectedBom),
    queryFn: () => fetchBom(selectedBom),
    enabled: selectedBom.length > 0,
  })

  const invalidate = async (): Promise<void> => {
    await queryClient.invalidateQueries({ queryKey: queryKeys.boms.all })
  }

  const create = useMutation({
    mutationFn: createBom,
    onSuccess: async (bom) => {
      setSelectedBom(bom.id)
      await invalidate()
    },
  })
  const addLine = useMutation({
    mutationFn: (args: { id: string; body: Parameters<typeof addBomLine>[1] }) =>
      addBomLine(args.id, args.body),
    onSuccess: async (_, { id }) => {
      setValidation(null)
      await queryClient.invalidateQueries({ queryKey: queryKeys.boms.detail(id) })
    },
  })
  const doValidate = useMutation({
    mutationFn: validateBom,
    onSuccess: (result) => setValidation(result),
  })
  const release = useMutation({
    mutationFn: releaseBom,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: queryKeys.boms.detail(selectedBom) })
      await invalidate()
    },
  })

  async function run(action: () => Promise<unknown>): Promise<void> {
    setError(null)
    setValidation(null)
    try {
      await action()
    } catch (caught) {
      setError(caught)
    }
  }

  return (
    <div className="space-y-4">
      <h1 className="text-lg font-semibold text-foreground">Bill of materials</h1>
      {error !== null && <ErrorState error={error} />}

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="BOM revisions">
          {canWrite && (
            <form
              className="mb-3 grid gap-2 md:grid-cols-3"
              onSubmit={(event: FormEvent) => {
                event.preventDefault()
                void run(() =>
                  create.mutateAsync({ assembly_part_number_id: assemblyId, revision_code: revisionCode }),
                )
              }}
            >
              <Select value={assemblyId} onChange={(e) => setAssemblyId(e.target.value)} required>
                <option value="">Assembly part number…</option>
                {(catalog.data?.items ?? []).map((item) => (
                  <option key={item.id} value={item.id}>{item.part_number}</option>
                ))}
              </Select>
              <Input placeholder="Revision" value={revisionCode} onChange={(e) => setRevisionCode(e.target.value)} required />
              <Button type="submit" disabled={create.isPending}>Create BOM</Button>
            </form>
          )}
          {boms.status === 'pending' ? (
            <Spinner />
          ) : boms.status === 'error' ? (
            <ErrorState error={boms.error} />
          ) : boms.data.items.length === 0 ? (
            <EmptyState title="No BOM revisions yet" />
          ) : (
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-muted-foreground">
                <tr><th className="py-2">Revision</th><th className="py-2">Status</th><th className="py-2" /></tr>
              </thead>
              <tbody>
                {boms.data.items.map((bom) => (
                  <tr key={bom.id} className="border-t border-border">
                    <td className="py-2 font-mono text-xs">{bom.revision_code}</td>
                    <td className="py-2">
                      <Badge tone={bom.status === 'RELEASED' ? 'success' : 'neutral'}>{bom.status}</Badge>
                    </td>
                    <td className="py-2 text-right">
                      <Button variant="ghost" onClick={() => setSelectedBom(bom.id)}>Open</Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>

        <Card title="BOM detail">
          {!selectedBom ? (
            <EmptyState title="Select a BOM revision" description="Open a revision to view and edit its lines." />
          ) : detail.status === 'pending' ? (
            <Spinner />
          ) : detail.status === 'error' ? (
            <ErrorState error={detail.error} />
          ) : (
            <div className="space-y-3">
              <div className="flex items-center gap-2 text-sm">
                <Badge tone={detail.data.status === 'RELEASED' ? 'success' : 'neutral'}>{detail.data.status}</Badge>
                {detail.data.released_at && <span className="text-xs text-muted-foreground">released {new Date(detail.data.released_at).toLocaleString()}</span>}
              </div>
              <table className="w-full text-sm">
                <thead className="text-left text-xs text-muted-foreground">
                  <tr><th className="py-1">Pos</th><th className="py-1">Part</th><th className="py-1">Qty</th></tr>
                </thead>
                <tbody>
                  {detail.data.lines.map((line) => (
                    <tr key={line.id} className="border-t border-border">
                      <td className="py-1 font-mono text-xs">{line.position}</td>
                      <td className="py-1">{line.part_number} <span className="text-muted-foreground">{line.name}</span></td>
                      <td className="py-1">{line.quantity}</td>
                    </tr>
                  ))}
                </tbody>
              </table>

              {detail.data.status === 'DRAFT' && canWrite && (
                <form
                  className="grid gap-2 md:grid-cols-4"
                  onSubmit={(event: FormEvent) => {
                    event.preventDefault()
                    void run(() =>
                      addLine.mutateAsync({
                        id: selectedBom,
                        body: { part_number_id: linePart, position: linePosition, quantity: lineQty },
                      }),
                    )
                  }}
                >
                  <Select value={linePart} onChange={(e) => setLinePart(e.target.value)} required>
                    <option value="">Part number…</option>
                    {(catalog.data?.items ?? []).map((item) => (
                      <option key={item.id} value={item.id}>{item.part_number}</option>
                    ))}
                  </Select>
                  <Input value={linePosition} onChange={(e) => setLinePosition(e.target.value)} placeholder="Position" required />
                  <Input type="number" min={1} max={10000} value={lineQty} onChange={(e) => setLineQty(Number(e.target.value))} />
                  <Button type="submit" disabled={addLine.isPending}>Add line</Button>
                </form>
              )}

              <div className="flex gap-2">
                <Button variant="secondary" onClick={() => void run(() => doValidate.mutateAsync(selectedBom))}>
                  Validate
                </Button>
                {detail.data.status === 'DRAFT' && canWrite && (
                  <Button disabled={release.isPending} onClick={() => void run(() => release.mutateAsync(selectedBom))}>
                    Release
                  </Button>
                )}
              </div>
              {validation?.bom_revision_id === selectedBom && validation.line_count === detail.data.lines.length && (
                <div className="rounded-md border border-border px-3 py-2 text-sm">
                  <span className={validation.valid ? 'text-success' : 'text-destructive'}>
                    {validation.valid ? 'BOM valid' : 'BOM invalid'}
                  </span>
                  <span className="text-xs text-muted-foreground"> · {validation.line_count} line(s)</span>
                  {validation.errors.length > 0 && (
                    <ul className="mt-1 list-disc pl-5 text-xs text-destructive">
                      {validation.errors.map((message) => <li key={message}>{message}</li>)}
                    </ul>
                  )}
                </div>
              )}
            </div>
          )}
        </Card>
      </div>
    </div>
  )
}