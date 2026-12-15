import { useQuery } from '@tanstack/react-query'
import { apiRequest } from '@/lib/api/client'

export type Sample = Record<string, number>
export interface Entry {
  id: string
  kind: string
  name: string
  state: string
  revision: number
  created_at: string
  actor: string
}
export interface Flight extends Entry {
  snapshot_id: string
  vehicle_id: string
  operator: string
  vehicle: string
  mission: string
  campaign: string
  firmware: string
  snapshot_hash: string
  as_tested_sha256?: string
  parts: { serial_number: string; part_id: string }[]
}
export interface Anomaly {
  id: string
  metric: string
  timestamp: number
  severity: string
  observed_value: number
  expected_range: (number | null)[]
}
export interface Analysis extends Entry {
  flight_id: string
  metrics: Sample
  timeline: Sample[]
  anomalies: Anomaly[]
  plan: { completion_pct?: number; mean_deviation_m?: number }
}
export interface Issue extends Entry {
  flight_id: string
  severity: string
  category: string
  corrective?: string
  opened_by?: string
  closure_verification?: { version: number }
  history: { state: string; evidence: string; at: string; by: string }[]
  comparison?: { anomalies: number[]; before: string; after: string }
}
export interface Report extends Entry {
  flight_id: string
  analysis_id: string
  generated_at?: string
  reason?: string
  inputs_sha256?: string
}
export interface Run extends Entry {
  flight_id: string
  result: string
  evidence: string
  case_id: string
  telemetry_acceptance?: { measured_outcome?: { status: string } }
}
export interface Log extends Entry {
  flight_id: string
  format: string
  reason?: string
  count?: number
  sha256: string
}

export function useRecords<T extends Entry>(path: string, enabled = true, poll?: number) {
  return useQuery({
    queryKey: ['engineering', path],
    queryFn: () => apiRequest<T[]>(path),
    enabled,
    refetchInterval: poll,
  })
}

export function label(entry: Entry) {
  return entry.name || entry.id.slice(0, 8)
}

export function pretty(key: string) {
  return key.replaceAll('_', ' ')
}

export const sections: Record<string, string> = {
  dashboard: 'Flight review',
  campaigns: 'Test campaigns',
  flights: 'Flights & logs',
  quality: 'Quality & corrective actions',
  production: 'Production',
  simulator: 'Simulator regression',
  evidence: 'Evidence search',
}
