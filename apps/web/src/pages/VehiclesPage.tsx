import { useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import type { UpdateVehicleRequest, Vehicle, VehicleStatus } from '@shared'

import { Button, Card, EmptyState, ErrorState, Input, Select, Spinner, StatusBadge } from '@/components/ui'
import { createVehicle, fetchVehicles, updateVehicle } from '@/lib/api/endpoints'
import { useAuth } from '@/lib/auth/AuthContext'
import { queryKeys } from '@/lib/query/keys'

const STATUSES: VehicleStatus[] = ['ACTIVE', 'MAINTENANCE', 'GROUNDED', 'RETIRED']

interface FormState {
  serial_number: string
  model: string
  firmware_version: string
  status: VehicleStatus
}

const EMPTY_FORM: FormState = {
  serial_number: '',
  model: 'AT-1',
  firmware_version: 'FW-1.4.2',
  status: 'ACTIVE',
}

export function VehiclesPage(): JSX.Element {
  const { can } = useAuth()
  const queryClient = useQueryClient()
  const [form, setForm] = useState<FormState>(EMPTY_FORM)
  const [formError, setFormError] = useState<unknown>(null)

  const canWrite = can('vehicle:write')

  const list = useQuery({
    queryKey: queryKeys.vehicles.list({ limit: 50 }),
    queryFn: () => fetchVehicles({ limit: 50 }),
  })

  const create = useMutation({
    mutationFn: createVehicle,
    onSuccess: async () => {
      setForm(EMPTY_FORM)
      await queryClient.invalidateQueries({ queryKey: queryKeys.vehicles.all })
    },
  })

  const update = useMutation({
    mutationFn: ({ id, body }: { id: string; body: UpdateVehicleRequest }) => updateVehicle(id, body),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: queryKeys.vehicles.all })
    },
  })

  async function onCreate(event: FormEvent): Promise<void> {
    event.preventDefault()
    setFormError(null)
    try {
      await create.mutateAsync(form)
    } catch (caught) {
      setFormError(caught)
    }
  }

  return (
    <div className="space-y-4">
      <h1 className="text-lg font-semibold text-foreground">Vehicles</h1>

      {canWrite && (
        <Card title="Register a vehicle">
          <form className="grid gap-3 md:grid-cols-4" onSubmit={onCreate}>
            <Input
              placeholder="Serial number"
              value={form.serial_number}
              onChange={(event) => setForm({ ...form, serial_number: event.target.value })}
              required
            />
            <Input
              placeholder="Model"
              value={form.model}
              onChange={(event) => setForm({ ...form, model: event.target.value })}
              required
            />
            <Input
              placeholder="Firmware"
              value={form.firmware_version}
              onChange={(event) => setForm({ ...form, firmware_version: event.target.value })}
            />
            <div className="flex gap-2">
              <Select
                value={form.status}
                onChange={(event) => setForm({ ...form, status: event.target.value as VehicleStatus })}
              >
                {STATUSES.map((status) => (
                  <option key={status} value={status}>
                    {status}
                  </option>
                ))}
              </Select>
              <Button type="submit" disabled={create.isPending}>
                {create.isPending ? 'Saving…' : 'Create'}
              </Button>
            </div>
          </form>
          {formError !== null && (
            <div className="mt-3">
              <ErrorState error={formError} />
            </div>
          )}
        </Card>
      )}

      <Card title="Registry">
        {list.status === 'pending' ? (
          <Spinner />
        ) : list.status === 'error' ? (
          <ErrorState error={list.error} onRetry={() => void list.refetch()} />
        ) : list.data.items.length === 0 ? (
          <EmptyState title="No vehicles yet" description="Register the first airframe above." />
        ) : (
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-muted-foreground">
              <tr>
                <th className="py-2">Serial</th>
                <th className="py-2">Model</th>
                <th className="py-2">Firmware</th>
                <th className="py-2">Status</th>
              </tr>
            </thead>
            <tbody>
              {list.data.items.map((vehicle: Vehicle) => (
                <tr key={vehicle.id} className="border-t border-border">
                  <td className="py-2 font-mono text-xs">{vehicle.serial_number}</td>
                  <td className="py-2">{vehicle.model}</td>
                  <td className="py-2 text-muted-foreground">{vehicle.firmware_version || '—'}</td>
                  <td className="py-2">
                    {canWrite ? (
                      <Select
                        value={vehicle.status}
                        disabled={update.isPending}
                        onChange={(event) =>
                          update.mutate({
                            id: vehicle.id,
                            body: { status: event.target.value as VehicleStatus },
                          })
                        }
                      >
                        {STATUSES.map((status) => (
                          <option key={status} value={status}>
                            {status}
                          </option>
                        ))}
                      </Select>
                    ) : (
                      <StatusBadge status={vehicle.status} />
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {update.isError && (
          <div className="mt-3">
            <ErrorState error={update.error} />
          </div>
        )}
      </Card>
    </div>
  )
}
