import { useQuery } from '@tanstack/react-query'

import { Management } from './Management'
import { useAuth } from '@/lib/auth/AuthContext'
import { Card, ErrorState, Spinner } from '@/components/ui'
import { fetchAuditEvents, fetchSystemHealth, fetchVehicles } from '@/lib/api/endpoints'
import { queryKeys } from '@/lib/query/keys'

export function DashboardPage(): JSX.Element {
  const { can } = useAuth()
  const health = useQuery({
    queryKey: queryKeys.system.health,
    queryFn: fetchSystemHealth,
    refetchInterval: 15_000,
  })
  const vehicles = useQuery({
    queryKey: queryKeys.vehicles.list({ limit: 5 }),
    queryFn: () => fetchVehicles({ limit: 5 }),
  })
  const audit = useQuery({
    enabled: can('audit:read'),
    queryKey: queryKeys.audit.list({ limit: 5 }),
    queryFn: () => fetchAuditEvents({ limit: 5 }),
  })

  return (
    <div className="space-y-4">
      <h1>Management overview</h1>
      <div className="grid gap-4 md:grid-cols-3">
        <Card title="Platform health">
          {health.status === 'pending' ? (
            <Spinner />
          ) : health.status === 'error' ? (
            <ErrorState error={health.error} onRetry={() => void health.refetch()} />
          ) : (
            <ul className="space-y-1 text-sm">
              {Object.entries(health.data.services).map(([name, serviceStatus]) => (
                <li key={name} className="flex items-center justify-between">
                  <span className="capitalize text-muted-foreground">{name}</span>
                  <span
                    className={
                      serviceStatus === 'ok' ? 'text-success-foreground' : 'text-warning-foreground'
                    }
                  >
                    {serviceStatus}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card title="Vehicles">
          {vehicles.status === 'pending' ? (
            <Spinner />
          ) : vehicles.status === 'error' ? (
            <ErrorState error={vehicles.error} />
          ) : (
            <div>
              <div className="text-3xl font-semibold text-foreground">{vehicles.data.total}</div>
              <p className="text-xs text-muted-foreground">registered airframes</p>
            </div>
          )}
        </Card>

        {can('audit:read') && (
          <Card title="Audit events">
            {audit.status === 'pending' ? (
              <Spinner />
            ) : audit.status === 'error' ? (
              <ErrorState error={audit.error} />
            ) : (
              <div>
                <div className="text-3xl font-semibold text-foreground">{audit.data.total}</div>
                <p className="text-xs text-muted-foreground">recorded facts</p>
              </div>
            )}
          </Card>
        )}
      </div>
      <Management />
    </div>
  )
}
