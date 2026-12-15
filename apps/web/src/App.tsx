import type { ReactNode } from 'react'
import { QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'

import { Card, Spinner } from '@/components/ui'
import { AppLayout } from '@/layout/AppLayout'
import { AuthProvider, useAuth } from '@/lib/auth/AuthContext'
import { queryClient } from '@/lib/query/queryClient'
import { AdminPage } from '@/pages/AdminPage'
import { AuditPage } from '@/pages/AuditPage'
import { BomsPage } from '@/pages/BomsPage'
import { ConfigurationsPage } from '@/pages/ConfigurationsPage'
import { DashboardPage } from '@/pages/DashboardPage'
import { EngineeringPage } from '@/pages/EngineeringPage'
import { HealthPage } from '@/pages/HealthPage'
import { LoginPage } from '@/pages/LoginPage'
import { PartsPage } from '@/pages/PartsPage'
import { ReportsPage } from '@/pages/ReportsPage'
import { VehiclesPage } from '@/pages/VehiclesPage'

function Protected({ children }: { children: ReactNode }): JSX.Element {
  const { status } = useAuth()
  if (status === 'loading') {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background">
        <Spinner label="Restoring session…" />
      </div>
    )
  }
  if (status !== 'authenticated') return <Navigate to="/login" replace />
  return <>{children}</>
}

function NotFound(): JSX.Element {
  return (
    <Card title="Not found">
      <p className="text-sm text-muted-foreground">This page does not exist.</p>
    </Card>
  )
}

export function App(): JSX.Element {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AuthProvider>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route
              element={
                <Protected>
                  <AppLayout />
                </Protected>
              }
            >
              <Route path="/" element={<Navigate to="/dashboard" replace />} />
              {[
                'dashboard',
                'campaigns',
                'flights',
                'quality',
                'production',
                'simulator',
                'evidence',
              ].map((section) => (
                <Route
                  key={section}
                  path={'/' + section}
                  element={<EngineeringPage key={section} section={section} />}
                />
              ))}
              <Route path="/vehicles" element={<VehiclesPage />} />
              <Route path="/reports" element={<ReportsPage />} />
              <Route path="/configurations" element={<ConfigurationsPage />} />
              <Route path="/parts" element={<PartsPage />} />
              <Route path="/boms" element={<BomsPage />} />
              <Route path="/audit" element={<AuditPage />} />
              <Route path="/admin" element={<AdminPage />} />
              <Route path="/overview" element={<DashboardPage />} />
              <Route path="/health" element={<HealthPage />} />
              <Route path="*" element={<NotFound />} />
            </Route>
          </Routes>
        </AuthProvider>
      </BrowserRouter>
    </QueryClientProvider>
  )
}
