import { useQuery } from '@tanstack/react-query'

import { RBAC_CAPABILITIES } from '@shared'

import { Badge, Card, EmptyState, ErrorState, Spinner } from '@/components/ui'
import { fetchUsers } from '@/lib/api/endpoints'
import { queryKeys } from '@/lib/query/keys'

export function AdminPage(): JSX.Element {
  const users = useQuery({
    queryKey: queryKeys.users.list({ limit: 50 }),
    queryFn: () => fetchUsers({ limit: 50 }),
  })

  return (
    <div className="space-y-4">
      <h1 className="text-lg font-semibold text-foreground">Administration</h1>

      <Card title="Users">
        {users.status === 'pending' ? (
          <Spinner />
        ) : users.status === 'error' ? (
          <ErrorState error={users.error} onRetry={() => void users.refetch()} />
        ) : users.data.items.length === 0 ? (
          <EmptyState title="No users" />
        ) : (
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-muted-foreground">
              <tr>
                <th className="py-2">Email</th>
                <th className="py-2">Name</th>
                <th className="py-2">Roles</th>
                <th className="py-2">Active</th>
              </tr>
            </thead>
            <tbody>
              {users.data.items.map((user) => (
                <tr key={user.id} className="border-t border-border">
                  <td className="py-2">{user.email}</td>
                  <td className="py-2 text-muted-foreground">{user.full_name}</td>
                  <td className="py-2">
                    <div className="flex flex-wrap gap-1">
                      {user.roles.map((role) => (
                        <Badge key={role} tone="info">
                          {role}
                        </Badge>
                      ))}
                    </div>
                  </td>
                  <td className="py-2">{user.is_active ? 'yes' : 'no'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      <Card title="RBAC reference (server-enforced)">
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-muted-foreground">
            <tr>
              <th className="py-2">Capability</th>
              <th className="py-2">Roles</th>
            </tr>
          </thead>
          <tbody>
            {RBAC_CAPABILITIES.map((capability) => (
              <tr key={capability.id} className="border-t border-border">
                <td className="py-2">
                  <div className="font-medium text-foreground">{capability.label}</div>
                  <div className="text-xs text-muted-foreground">{capability.description}</div>
                </td>
                <td className="py-2 text-xs text-muted-foreground">{capability.roles.join(', ')}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  )
}
