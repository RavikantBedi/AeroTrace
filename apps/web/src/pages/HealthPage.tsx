import { useQuery } from '@tanstack/react-query'

import { Card, ErrorState, Spinner } from '@/components/ui'
import { fetchSystemHealth, fetchSystemInfo } from '@/lib/api/endpoints'
import { queryKeys } from '@/lib/query/keys'

export function HealthPage(): JSX.Element {
  const health = useQuery({
    queryKey: queryKeys.system.health,
    queryFn: fetchSystemHealth,
    refetchInterval: 10_000,
  })
  const info = useQuery({ queryKey: queryKeys.system.info, queryFn: fetchSystemInfo })

  return (
    <div className="space-y-4">
      <h1 className="text-lg font-semibold text-foreground">System health</h1>

      <Card title="Service readiness">
        {health.status === 'pending' ? (
          <Spinner />
        ) : health.status === 'error' ? (
          <ErrorState error={health.error} onRetry={() => void health.refetch()} />
        ) : (
          <ul className="space-y-2 text-sm">
            {Object.entries(health.data.services).map(([name, serviceStatus]) => (
              <li key={name} className="flex items-center justify-between border-b border-border py-1">
                <span className="capitalize text-muted-foreground">{name}</span>
                <span className={serviceStatus === 'ok' ? 'text-success' : 'text-warning'}>
                  {serviceStatus}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card title="Environment">
        {info.status === 'pending' ? (
          <Spinner />
        ) : info.status === 'error' ? (
          <ErrorState error={info.error} onRetry={() => void info.refetch()} />
        ) : (
          <dl className="grid grid-cols-2 gap-2 text-sm">
            <dt className="text-muted-foreground">Service</dt>
            <dd>{info.data.service}</dd>
            <dt className="text-muted-foreground">Version</dt>
            <dd>{info.data.version}</dd>
            <dt className="text-muted-foreground">Environment</dt>
            <dd>{info.data.environment}</dd>
            <dt className="text-muted-foreground">OpenTelemetry</dt>
            <dd>{info.data.otel_enabled ? 'enabled' : 'disabled'}</dd>
            <dt className="text-muted-foreground">Event backbone</dt>
            <dd>{info.data.kafka_enabled ? 'enabled' : 'disabled'}</dd>
            <dt className="text-muted-foreground">Data label</dt>
            <dd className="text-warning">{info.data.demo_data_label}</dd>
          </dl>
        )}
      </Card>
    </div>
  )
}
