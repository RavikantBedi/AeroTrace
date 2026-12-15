import { useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { Button, Card, EmptyState, ErrorState, Input, Select, Spinner } from '@/components/ui'
import {
  createPart,
  createPartNumber,
  fetchPartNumbers,
  fetchPartVehicles,
  fetchParts,
  fetchVehicleParts,
  installPart,
  removePart,
} from '@/lib/api/endpoints'
import { useAuth } from '@/lib/auth/AuthContext'
import { queryKeys } from '@/lib/query/keys'

export function PartsPage(): JSX.Element {
  const { can } = useAuth()
  const canWrite = can('part:write')
  const queryClient = useQueryClient()

  const [partNumber, setPartNumber] = useState('')
  const [partName, setPartName] = useState('')
  const [selectedCatalog, setSelectedCatalog] = useState('')
  const [serial, setSerial] = useState('')
  const [installPartId, setInstallPartId] = useState('')
  const [installVehicle, setInstallVehicle] = useState('')
  const [traceVehicle, setTraceVehicle] = useState('')
  const [tracePart, setTracePart] = useState('')
  const [error, setError] = useState<unknown>(null)

  const catalog = useQuery({
    queryKey: queryKeys.partNumbers.list,
    queryFn: () => fetchPartNumbers({ limit: 100 }),
  })
  const parts = useQuery({
    queryKey: queryKeys.parts.list({ limit: 100 }),
    queryFn: () => fetchParts({ limit: 100 }),
  })

  const invalidate = async (): Promise<void> => {
    await queryClient.invalidateQueries({ queryKey: queryKeys.parts.all })
    await queryClient.invalidateQueries({ queryKey: queryKeys.partNumbers.all })
  }

  const createCatalog = useMutation({
    mutationFn: createPartNumber,
    onSuccess: async () => {
      setPartNumber('')
      setPartName('')
      await invalidate()
    },
  })
  const createSerialized = useMutation({
    mutationFn: createPart,
    onSuccess: async () => {
      setSerial('')
      await invalidate()
    },
  })
  const install = useMutation({
    mutationFn: installPart,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['genealogy'] })
      await invalidate()
    },
  })
  const uninstall = useMutation({
    mutationFn: removePart,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['genealogy'] })
      await invalidate()
    },
  })

  const vehicleTrace = useQuery({
    queryKey: queryKeys.genealogy.vehicleParts(traceVehicle, false),
    queryFn: () => fetchVehicleParts(traceVehicle, false),
    enabled: traceVehicle.length > 0,
  })
  const partTrace = useQuery({
    queryKey: queryKeys.genealogy.partVehicles(tracePart),
    queryFn: () => fetchPartVehicles(tracePart),
    enabled: tracePart.length > 0,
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
      <h1 className="text-lg font-semibold text-foreground">Parts &amp; inventory</h1>
      {error !== null && <ErrorState error={error} />}

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Part catalog">
          {canWrite && (
            <form
              className="mb-3 grid gap-2 md:grid-cols-3"
              onSubmit={(event: FormEvent) => {
                event.preventDefault()
                void run(() => createCatalog.mutateAsync({ part_number: partNumber, name: partName }))
              }}
            >
              <Input placeholder="PN (e.g. BATT-001)" value={partNumber} onChange={(e) => setPartNumber(e.target.value)} required />
              <Input placeholder="Name" value={partName} onChange={(e) => setPartName(e.target.value)} required />
              <Button type="submit" disabled={createCatalog.isPending}>Add part number</Button>
            </form>
          )}
          {catalog.status === 'pending' ? (
            <Spinner />
          ) : catalog.status === 'error' ? (
            <ErrorState error={catalog.error} />
          ) : (
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-muted-foreground">
                <tr><th className="py-2">Part number</th><th className="py-2">Name</th><th className="py-2">Category</th></tr>
              </thead>
              <tbody>
                {catalog.data.items.map((item) => (
                  <tr key={item.id} className="border-t border-border">
                    <td className="py-2 font-mono text-xs">{item.part_number}</td>
                    <td className="py-2">{item.name}</td>
                    <td className="py-2 text-muted-foreground">{item.category || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>

        <Card title="Serialized parts">
          {canWrite && (
            <form
              className="mb-3 grid gap-2 md:grid-cols-3"
              onSubmit={(event: FormEvent) => {
                event.preventDefault()
                void run(() =>
                  createSerialized.mutateAsync({ part_number_id: selectedCatalog, serial_number: serial }),
                )
              }}
            >
              <Select value={selectedCatalog} onChange={(e) => setSelectedCatalog(e.target.value)} required>
                <option value="">Part number…</option>
                {(catalog.data?.items ?? []).map((item) => (
                  <option key={item.id} value={item.id}>{item.part_number}</option>
                ))}
              </Select>
              <Input placeholder="Serial number" value={serial} onChange={(e) => setSerial(e.target.value)} required />
              <Button type="submit" disabled={createSerialized.isPending}>Add part</Button>
            </form>
          )}
          {parts.status === 'pending' ? (
            <Spinner />
          ) : parts.status === 'error' ? (
            <ErrorState error={parts.error} />
          ) : parts.data.items.length === 0 ? (
            <EmptyState title="No parts yet" />
          ) : (
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-muted-foreground">
                <tr><th className="py-2">Serial</th><th className="py-2">Part</th><th className="py-2">Status</th></tr>
              </thead>
              <tbody>
                {parts.data.items.map((part) => (
                  <tr key={part.id} className="border-t border-border">
                    <td className="py-2 font-mono text-xs">{part.serial_number}</td>
                    <td className="py-2">{part.part_number}</td>
                    <td className="py-2 text-muted-foreground">{part.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Install / remove">
          {canWrite ? (
            <div className="space-y-2">
              <Select value={installPartId} onChange={(e) => setInstallPartId(e.target.value)}>
                <option value="">Select part…</option>
                {(parts.data?.items ?? []).map((part) => (
                  <option key={part.id} value={part.id}>{part.serial_number} ({part.status})</option>
                ))}
              </Select>
              <Input placeholder="Vehicle id (UUID)" value={installVehicle} onChange={(e) => setInstallVehicle(e.target.value)} />
              <div className="flex gap-2">
                <Button
                  disabled={!installPartId || !installVehicle || install.isPending}
                  onClick={() => void run(() => install.mutateAsync({ part_id: installPartId, vehicle_id: installVehicle }))}
                >
                  Install
                </Button>
                <Button
                  variant="secondary"
                  disabled={!installPartId || uninstall.isPending}
                  onClick={() => void run(() => uninstall.mutateAsync({ part_id: installPartId }))}
                >
                  Remove
                </Button>
              </div>
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">Write permission required.</p>
          )}
        </Card>

        <Card title="Traceability">
          <div className="space-y-3">
            <div className="flex gap-2">
              <Input placeholder="Vehicle id (UUID)" value={traceVehicle} onChange={(e) => setTraceVehicle(e.target.value)} />
            </div>
            {vehicleTrace.isLoading && <Spinner />}
            {vehicleTrace.isError && <ErrorState error={vehicleTrace.error} />}
            {vehicleTrace.status === 'success' && (
              <table className="w-full text-sm">
                <thead className="text-left text-xs text-muted-foreground">
                  <tr><th className="py-1">Serial</th><th className="py-1">Part</th><th className="py-1">State</th></tr>
                </thead>
                <tbody>
                  {vehicleTrace.data.map((row) => (
                    <tr key={row.installation_id} className="border-t border-border">
                      <td className="py-1 font-mono text-xs">{row.serial_number}</td>
                      <td className="py-1">{row.part_number}</td>
                      <td className="py-1 text-muted-foreground">{row.removed_at ? 'removed' : 'installed'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            <div className="flex gap-2">
              <Select value={tracePart} onChange={(e) => setTracePart(e.target.value)}>
                <option value="">Select part…</option>
                {(parts.data?.items ?? []).map((part) => (
                  <option key={part.id} value={part.id}>{part.serial_number}</option>
                ))}
              </Select>
            </div>
            {partTrace.isLoading && <Spinner />}
            {partTrace.isError && <ErrorState error={partTrace.error} />}
            {partTrace.status === 'success' && (
              <ul className="space-y-1 text-sm">
                {partTrace.data.map((row) => (
                  <li key={row.installation_id} className="flex justify-between border-t border-border py-1">
                    <span className="font-mono text-xs">{row.vehicle_id}</span>
                    <span className="text-muted-foreground">{row.removed_at ? 'removed' : 'installed'}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </Card>
      </div>
    </div>
  )
}