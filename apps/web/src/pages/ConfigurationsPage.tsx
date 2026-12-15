import { useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { Badge, Button, Card, EmptyState, ErrorState, Input, Select, Spinner } from '@/components/ui'
import {
  createConfiguration,
  fetchBom,
  fetchConfigurations,
  fetchSnapshots,
  fetchVehicles,
  freezeConfiguration,
} from '@/lib/api/endpoints'
import { useAuth } from '@/lib/auth/AuthContext'
import { queryKeys } from '@/lib/query/keys'

export function ConfigurationsPage(): JSX.Element {
  const { can } = useAuth()
  const canWrite = can('vehicle:write')
  const queryClient = useQueryClient()

  const [vehicleId, setVehicleId] = useState('')
  const [firmware, setFirmware] = useState('FW-1.0.0')
  const [bomInput, setBomInput] = useState('')
  const [viewBom, setViewBom] = useState('')
  const [error, setError] = useState<unknown>(null)

  const vehicles = useQuery({
    queryKey: queryKeys.vehicles.list({ limit: 100 }),
    queryFn: () => fetchVehicles({ limit: 100 }),
  })
  const configurations = useQuery({
    queryKey: queryKeys.configurations.list(vehicleId),
    queryFn: () => fetchConfigurations(vehicleId),
    enabled: vehicleId.length > 0,
  })
  const snapshots = useQuery({
    queryKey: queryKeys.configurations.snapshots(vehicleId),
    queryFn: () => fetchSnapshots(vehicleId),
    enabled: vehicleId.length > 0,
  })
  const bomDetail = useQuery({
    queryKey: queryKeys.boms.detail(viewBom),
    queryFn: () => fetchBom(viewBom),
    enabled: viewBom.length > 0,
  })

  const create = useMutation({
    mutationFn: () =>
      createConfiguration(vehicleId, {
        firmware_version: firmware,
        bom_revision_id: bomInput.trim() ? bomInput.trim() : null,
      }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: queryKeys.configurations.list(vehicleId) })
    },
  })
  const freeze = useMutation({
    mutationFn: freezeConfiguration,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: queryKeys.configurations.list(vehicleId) })
      await queryClient.invalidateQueries({ queryKey: queryKeys.configurations.snapshots(vehicleId) })
    },
  })

  async function run(action: () => Promise<unknown>): Promise<void> {
    setError(null)
    try {
      await action()
    } catch (caught) {
      setError(caught)
    }
  }

  return (
    <div className="space-y-4">
      <h1 className="text-lg font-semibold text-foreground">Configurations</h1>
      {error !== null && <ErrorState error={error} />}

      <Card title="Vehicle">
        <Select value={vehicleId} onChange={(e) => {
          setViewBom('')
          setBomInput('')
          setVehicleId(e.target.value)
        }}>
          <option value="">Select a vehicle…</option>
          {(vehicles.data?.items ?? []).map((vehicle) => (
            <option key={vehicle.id} value={vehicle.id}>
              {vehicle.serial_number} — {vehicle.model}
            </option>
          ))}
        </Select>
      </Card>

      {vehicleId && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card title="Configuration revisions">
            {canWrite && (
              <form
                className="mb-3 grid gap-2 md:grid-cols-3"
                onSubmit={(event: FormEvent) => {
                  event.preventDefault()
                  void run(() => create.mutateAsync())
                }}
              >
                <Input value={firmware} onChange={(e) => setFirmware(e.target.value)} placeholder="Firmware" required />
                <Input
                  value={bomInput}
                  onChange={(e) => setBomInput(e.target.value)}
                  placeholder="BOM revision id (optional)"
                />
                <Button type="submit" disabled={create.isPending}>Create revision</Button>
              </form>
            )}
            {configurations.status === 'pending' ? (
              <Spinner />
            ) : configurations.status === 'error' ? (
              <ErrorState error={configurations.error} />
            ) : configurations.data.length === 0 ? (
              <EmptyState title="No configuration revisions" />
            ) : (
              <table className="w-full text-sm">
                <thead className="text-left text-xs text-muted-foreground">
                  <tr><th className="py-2">Rev</th><th className="py-2">Firmware</th><th className="py-2">Status</th><th className="py-2" /></tr>
                </thead>
                <tbody>
                  {configurations.data.map((revision) => (
                    <tr key={revision.id} className="border-t border-border">
                      <td className="py-2">{revision.revision_number}</td>
                      <td className="py-2 text-muted-foreground">{revision.firmware_version || '—'}</td>
                      <td className="py-2">
                        <Badge tone={revision.status === 'FROZEN' ? 'success' : 'neutral'}>{revision.status}</Badge>
                      </td>
                      <td className="py-2 text-right">
                        {revision.status === 'DRAFT' && canWrite && (
                          <Button
                            variant="secondary"
                            disabled={freeze.isPending}
                            onClick={() => void run(() => freeze.mutateAsync(revision.id))}
                          >
                            Freeze
                          </Button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Card>

          <Card title="Immutable snapshots">
            {snapshots.status === 'pending' ? (
              <Spinner />
            ) : snapshots.status === 'error' ? (
              <ErrorState error={snapshots.error} />
            ) : snapshots.data.length === 0 ? (
              <EmptyState title="No snapshots yet" description="Freeze a draft revision to create one." />
            ) : (
              <table className="w-full text-sm">
                <thead className="text-left text-xs text-muted-foreground">
                  <tr><th className="py-2">Rev</th><th className="py-2">Hash</th><th className="py-2">BOM</th></tr>
                </thead>
                <tbody>
                  {snapshots.data.map((snapshot) => (
                    <tr key={snapshot.id} className="border-t border-border">
                      <td className="py-2">{snapshot.revision_number}</td>
                      <td className="py-2 font-mono text-[11px] text-muted-foreground">{snapshot.snapshot_hash.slice(0, 16)}…</td>
                      <td className="py-2">
                        {snapshot.bom_revision_id ? (
                          <Button variant="ghost" onClick={() => setViewBom(snapshot.bom_revision_id ?? '')}>
                            View BOM
                          </Button>
                        ) : (
                          <span className="text-xs text-muted-foreground">none</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {viewBom && bomDetail.isPending && <Spinner />}
            {viewBom && bomDetail.isError && <ErrorState error={bomDetail.error} />}
            {viewBom && bomDetail.status === 'success' && (
              <div className="mt-3 rounded-md border border-border p-3">
                <div className="mb-1 text-xs text-muted-foreground">
                  Configuration → BOM ({bomDetail.data.revision_code}, {bomDetail.data.status})
                </div>
                <ul className="text-sm">
                  {bomDetail.data.lines.map((line) => (
                    <li key={line.id} className="flex justify-between border-t border-border py-1">
                      <span>{line.position} · {line.part_number}</span>
                      <span className="text-muted-foreground">×{line.quantity}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </Card>
        </div>
      )}
    </div>
  )
}