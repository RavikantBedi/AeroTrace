import { useQuery } from '@tanstack/react-query'

import { Card, EmptyState, ErrorState, Spinner } from '@/components/ui'
import { fetchAuditEvents } from '@/lib/api/endpoints'
import { queryKeys } from '@/lib/query/keys'

export function AuditPage(): JSX.Element {
  const query = useQuery({
    queryKey: queryKeys.audit.list({ limit: 50 }),
    queryFn: () => fetchAuditEvents({ limit: 50 }),
  })

  return (
    <div className="space-y-4">
      <h1 className="text-lg font-semibold text-foreground">Audit trail</h1>
      <Card title="Recent events">
        {query.status === 'pending' ? (
          <Spinner />
        ) : query.status === 'error' ? (
          <ErrorState error={query.error} onRetry={() => void query.refetch()} />
        ) : query.data.items.length === 0 ? (
          <EmptyState
            title="No audit events yet"
            description="Events appear as vehicles and users are created."
          />
        ) : (
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-muted-foreground">
              <tr>
                <th className="py-2">Occurred</th>
                <th className="py-2">Event</th>
                <th className="py-2">Action</th>
                <th className="py-2">Actor</th>
                <th className="py-2">Correlation</th>
              </tr>
            </thead>
            <tbody>
              {query.data.items.map((event) => (
                <tr key={event.id} className="border-t border-border">
                  <td className="py-2 text-xs text-muted-foreground">
                    {new Date(event.occurred_at).toLocaleString()}
                  </td>
                  <td className="py-2 font-mono text-xs">{event.source_event_type}</td>
                  <td className="py-2">{event.action}</td>
                  <td className="py-2 text-muted-foreground">{event.actor_email ?? '—'}</td>
                  <td className="id-text py-2">{event.correlation_id ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  )
}
