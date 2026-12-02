import { useEffect, useState } from 'react'
import { publicDemo } from './demo/mode'
export type Row = Record<string, unknown>
export type Metrics = { f1: number | null; average_precision: number | null; balanced_accuracy: number | null; precision: number | null; recall: number | null }
export type Run = { id: string; scenario: string; status: string; batches: number; started: string; model_version: string }
export type Model = { version: string; algorithm: string; active: boolean; status: string; threshold: number; rollback_eligible: boolean; features: string[]; validation: Metrics; lineage: Row; run_id: string; created: number; artifact_status?: string; rejection_reasons?: string[] | string }
export type Operation = { status: string; kind?: string; error?: string; progress?: { run: string; batches: number; expected: number; scenario: string } }
export type Page<T> = { items: T[]; offset: number; limit: number }
export type EventRow = { run: string; sequence: number; kind: string; subject: string; created: string }
export type History = { sequence: number; measurement: Metrics | null; arrival: number | null; payload: { model_version?: string; reference_id?: string } }
export async function request<T>(path: string, signal?: AbortSignal, body?: unknown): Promise<T> {
  if (publicDemo) {
    const { readRecorded } = await import('./demo/provider')
    return readRecorded(path, body) as T
  }
  const response = await fetch('/api' + path, body === undefined ? { signal } :
    { signal, method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  if (!response.ok) {
    const value = await response.json().catch(() => ({}))
    throw new Error(typeof value.detail === 'string' ? value.detail : 'Request could not be processed (' + response.status + ')')
  }
  return response.json()
}
export function useQuery<T>(path: string | null, interval = 0) {
  const [state, set] = useState<{ path?: string; data?: T; error?: string }>({})
  const [revision, change] = useState(0)
  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout> | undefined
    async function load() {
      try {
        const data = await request<T>(path!, controller.signal)
        if (!controller.signal.aborted) set({ path: path!, data })
      } catch (err) {
        if (!controller.signal.aborted) set({ path: path!, error: String(err instanceof Error ? err.message : err) })
      } finally {
        if (!controller.signal.aborted && interval && !publicDemo) timer = setTimeout(load, interval)
      }
    }
    void load()
    return () => { controller.abort(); clearTimeout(timer) }
  }, [path, interval, revision])
  return { ...(state.path === path ? state : {}), loading: Boolean(path && state.path !== path), refresh: () => change(n => n + 1) }
}
export function fmt(value: number | null | undefined, digits = 3) {
  return value == null || !Number.isFinite(value) ? 'Unavailable' : value.toLocaleString(undefined, { maximumFractionDigits: digits, minimumFractionDigits: digits })
}
export const label = (s: string) => s.replaceAll('_', ' ').toLowerCase().replace(/^./, x => x.toUpperCase())
export type RecordInput = { age: number; job: string; marital: string; education: string; default: string; housing: string; loan: string; pdays: number; previous: number; poutcome: string }

export type RegistryContext = { environment: string; registry: string; alias_version: string; serving_version: string; lifecycle_version: string | null }
export const percent = (value: number | null | undefined) => value == null ? 'Unavailable' : fmt(value * 100, 1) + '%'
export const featureName = (name: string) => (({poutcome:'Previous campaign outcome',pdays:'Days since previous contact'} as Record<string,string>)[name] ?? label(name))
