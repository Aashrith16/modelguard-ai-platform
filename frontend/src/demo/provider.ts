import recorded from './evidence.json'

type Batch = {
  sequence: number
  payload: {
    model_version?: string
    valid: number
    received: number
    rejected: number
    prediction_failures?: number
    quality?: string
    latency_ms?: number
    drift: { status: string; features: Record<string, Record<string, unknown>> }
  }
}
type Recording = {
  run: { id: string; scenario: string; batches: number }
  batches: Batch[]
  history: { sequence: number; arrival: number | null }[]
  diagnostics: unknown[]
  events: unknown[]
}
type Model = { version: string; active: boolean }
export const evidence = recorded as unknown as {
  source: string
  runs: Recording[]
  overview: Record<string, unknown>
  events: unknown[]
  benchmarks: unknown
  models: Model[]
  jobs: unknown[]
  sessions: unknown[]
  eligibility: Record<string, unknown>
  globals: Record<string, unknown>
  risk: unknown
}

export const examples = recorded.examples

export function readRecorded(path: string, body?: unknown): unknown {
  if (body !== undefined) throw new Error('Live actions require the full local application.')
  const [route, query] = path.split('?', 2)
  const params = new URLSearchParams(query)
  const run = evidence.runs.find(item => item.run.id === params.get('run'))
  const sequence = Number(params.get('batch'))
  const batch = sequence ? run?.batches.find(row => row.sequence === sequence) : run?.batches.at(-1)
  const feature = decodeURIComponent(route.split('/').at(-1) || '')
  switch (route) {
    case '/system/health': return { status: 'recorded demo' }
    case '/simulation/status': return { status: 'idle' }
    case '/simulation/runs': return evidence.runs.map(item => item.run)
    case '/overview': return { ...evidence.overview, operation: { status: 'idle' } }
    case '/models': return evidence.models
    case '/models/context': {
      const version = evidence.models.find(model => model.active)?.version
      return { environment: 'Historical Windows', registry: 'modelguard-production',
        alias_version: version, serving_version: null, lifecycle_version: null }
    }
    case '/events': {
      const limit = Number(params.get('limit') ?? 25)
      return { items: (run?.events ?? evidence.events).slice(0, limit), limit, offset: 0 }
    }
    case '/monitoring/history': return run?.history ?? []
    case '/experiments/comparison': return evidence.benchmarks
    case '/drift/features': return batch ?? null
    case '/drift/diagnostics':
      return batch && run?.diagnostics[run.batches.indexOf(batch)]
    case '/drift/history':
      return run?.batches.flatMap(row => {
        const detail = row.payload.drift.features[params.get('feature') ?? '']
        return detail ? [{ sequence: row.sequence, ...detail }] : []
      }) ?? []
    case '/retraining/eligibility': return evidence.eligibility[params.get('run') ?? ''] ?? null
    case '/retraining/jobs': return evidence.jobs
    case '/shadow/sessions': return evidence.sessions
    case '/explanations/models': return evidence.models
    case '/explanations/global': return evidence.globals[params.get('version') ?? ''] ?? null
    case '/uncertainty/metrics': return evidence.risk
  }
  if (route.startsWith('/drift/distributions/')) return batch?.payload.drift.features[feature] ?? null
  if (route.startsWith('/models/')) {
    const model = evidence.models.find(item => item.version === feature)
    return model ? { ...model, artifact_status: 'recorded metadata' } : null
  }
  throw new Error('This evidence is unavailable in the public demo.')
}
