import { Activity, BarChart3, CheckCircle2, Circle, Database, Layers, ListChecks, Target } from 'lucide-react'
import { useState } from 'react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ReferenceLine } from 'recharts'
import { fmt, label, request, useQuery } from './api'
import type { EventRow, History, Metrics, Model, Operation, Page, RecordInput, Run } from './api'
import { Badge, Empty, FeatureForm, Panel, QueryState, Select, Table, Trend, silver } from './ui'

type Measurement = { run: string; cohort: number; payload: { cohort_metrics: Metrics } }
type Lifecycle = { id: string; action: string; previous: string; target: string; status: string; created: string }
type Summary = { active: Model; measurement: Measurement | null; prediction_count: number; health: string; operation: Operation; latest_run: Run | null; lifecycle: Lifecycle[]; latest_job: { status: string } | null }
export function EventTable({ items }: { items: EventRow[] }) {
  return <Table heads={['Event','Batch','Time']} rows={items.map(e => [<span className="event-label" title={e.subject}><Activity size={15}/>{label(e.kind)}{e.subject ? ' · '+(e.subject.length>14?e.subject.slice(0,8)+'…':e.subject) : ''}</span>, e.sequence, <time dateTime={e.created} title={new Date(e.created).toLocaleString()}>{new Date(e.created).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit',hour12:false})}</time>])}/>
}
function MetricCard({ title, value, context, icon, accent }: { title: string; value: ReactNode; context: ReactNode; icon: ReactNode; accent?: boolean }) {
  return <div className="panel metric-card"><div className="metric-icon">{icon}</div><div><p>{title}</p><strong className={accent ? 'accent' : undefined}>{value}</strong><small>{context}</small></div></div>
}
export function Overview({ refresh }: { refresh: number }) {
  const q = useQuery<Summary>('/overview', refresh)
  const versions = useQuery<Model[]>('/models', refresh * 3)
  const stream = useQuery<Page<EventRow>>('/events?limit=5', refresh)
  const comparisons = useQuery<{ context: string; pooled?: { static: Metrics; adaptive: Metrics }; improved_cohorts?: number; post_switch_cohorts?: number; cohorts: { cohort: number; static: { metrics: Metrics }; adaptive: { metrics: Metrics } }[] | null }>('/experiments/comparison')
  const run = q.data?.measurement?.run ?? q.data?.latest_run?.id
  const history = useQuery<History[]>(run ? '/monitoring/history?run=' + run : null, refresh)
  const alerts = useQuery<Page<EventRow>>(run ? '/events?limit=200&run=' + run : null, refresh * 2)
  const [measure, change] = useState<keyof Metrics>('f1')
  const data = q.data
  const metrics = history.data?.map(r => ({ sequence: r.sequence, value: r.measurement?.[measure] })) ?? []
  const models = (versions.data ?? []).slice(0, 5)
  const drift = alerts.data?.items.find(r => r.kind === 'FEATURE_DRIFT_DETECTED')
  const switchAt = history.data?.find((r,i,a) => i > 0 && r.payload.model_version && r.payload.model_version !== a[i-1].payload.model_version)
  return <QueryState {...q} retry={q.refresh}>{data && <>
    <div className="metric-grid">
      <MetricCard title="Latest observed F1" value={fmt(data.measurement?.payload.cohort_metrics.f1)} context={data.measurement ? 'Replay cohort '+ data.measurement.cohort : 'Waiting for labels'} icon={<Target/>}/>
      <MetricCard title="Predictions processed" value={fmt(data.prediction_count,0)} context="Across persisted replay runs" icon={<Database/>}/>
      <MetricCard title="Active model" value={'v'+data.active.version} context={label(data.active.algorithm)+' · experimental'} icon={<Layers/>}/>
      <MetricCard title="System health" value={label(data.health)} context={'Worker '+label(data.operation.status).toLowerCase()} icon={<Activity/>} accent={data.health === 'healthy'}/>
    </div>
    <div className="overview-top">
      <Panel title="Model Performance Over Time" icon={<BarChart3/>} description="Stored cohort measurements from historical replay">
        <div className="control-row chart-controls"><Select label="Measure" value={measure} onChange={v => change(v as keyof Metrics)} options={[{value:'f1',label:'F1-score'},{value:'balanced_accuracy',label:'Balanced accuracy'},{value:'average_precision',label:'Average Precision'}]}/><span className="muted">{run ? 'Run '+run.slice(0,8) : 'No replay run'}</span></div>
        <QueryState {...history} retry={history.refresh}><Trend data={metrics} series={[{ key:'value', name: label(measure) }]} marks={<>{drift && <ReferenceLine x={drift.sequence} label={{value:'Drift',fill:silver,position:'insideTop'}} stroke={silver} strokeDasharray="3 5"/>}{switchAt && <ReferenceLine x={switchAt.sequence} label={{value:'Model switch',fill:silver,position:'insideTop'}} stroke={silver}/>}</>}/></QueryState>
      </Panel>
      <Panel title="Self-Healing Pipeline" icon={<ListChecks/>} description="Latest recorded lifecycle evidence">
        <ol className="timeline">{[
          ['Drift detection', drift ? 'Drift detected in selected replay' : 'No detected alert in selected replay', Boolean(drift)],
          ['Data validation', data.latest_run ? label(data.latest_run.scenario)+' replay' : 'No replay run', Boolean(data.latest_run)],
          ['Challenger training', data.latest_job ? label(data.latest_job.status) : 'No recorded job', Boolean(data.latest_job)],
          ['Model promotion', data.lifecycle.find(x=>x.action==='PROMOTION') ? 'Promotion recorded in development replay' : 'No recorded promotion', data.lifecycle.some(x=>x.action==='PROMOTION')],
          ['Rollback', data.lifecycle.find(x=>x.action==='ROLLBACK') ? 'Rollback recorded in registry history' : 'No recorded rollback', data.lifecycle.some(x=>x.action==='ROLLBACK')],
        ].map(([name,desc,done]) => <li key={String(name)}>{done ? <CheckCircle2 className="accent"/> : <Circle/>}<div><strong>{name}</strong><small>{desc}</small></div></li>)}</ol>
      </Panel>
    </div>
    <div className="overview-bottom">
      <Panel title="Recent Activity" icon={<Activity/>}><QueryState {...stream} retry={stream.refresh}><EventTable items={stream.data?.items ?? []}/></QueryState><Link className="text-link" to="/health">View operational events</Link></Panel>
      <Panel title="Model Comparison" icon={<Layers/>} description="Registry metrics use version-specific evaluation windows"><QueryState {...versions} retry={versions.refresh}><Table heads={['Version','Algorithm','Evaluation F1','Status']} rows={models.map(m => [<Link to="/models">v{m.version}</Link>,label(m.algorithm),fmt(m.validation?.f1),<Badge value={m.active ? 'champion' : m.status ?? 'registered'} positive={m.active}/>])}/></QueryState></Panel>
    </div>
    <Panel title="Static vs. Adaptive Replay" description={comparisons.data?.context}>
      <QueryState {...comparisons} retry={comparisons.refresh}>{comparisons.data?.cohorts?.length ? <>
        {comparisons.data.pooled && <Table heads={['Post-switch pooled','F1','Average Precision']} rows={(['static','adaptive'] as const).map(s=>[label(s),fmt(comparisons.data?.pooled?.[s].f1),fmt(comparisons.data?.pooled?.[s].average_precision)])}/>}
        <p className="muted">{comparisons.data.improved_cohorts != null ? 'F1 improved in '+comparisons.data.improved_cohorts+' of '+comparisons.data.post_switch_cohorts+' post-switch cohorts.' : 'Review individual cohorts for uneven outcomes.'}</p>
        <Trend data={comparisons.data.cohorts.map(x=>({sequence:x.cohort,static:x.static.metrics?.f1,adaptive:x.adaptive.metrics?.f1}))} series={[{key:'adaptive',name:'Adaptive F1'},{key:'static',name:'Static F1'}]}/>
      </> : <Empty/>}</QueryState>
    </Panel>
  </>}</QueryState>
}

type Pred = { record: number; cohort: number; version: string; score: number; class: number; threshold: number; latency_ms: number; target: number | null; arrival: number | null }
type Selective = { decision: string; reason: string | null; original_class: number; raw_score: number; threshold: number; calibration_status: string; entropy_nats: number; distance: number }
type Risk = { version: string; margin: number; risk_coverage: { margin: number; selective: { coverage: number; risk: number; abstained: number; class_coverage: Record<string,number> }; random: { risk: number } }[]; calibration: Record<string,{ brier:number; ece:number; curve:{mean_score:number;event_rate:number}[] }> }
export function useAction() {
  const [state,set] = useState<{busy:boolean; message?: string; error?: string}>({busy:false})
  async function run<T>(path: string, payload: unknown, done?: (data:T)=>void) {
    set({busy:true})
    try { const data=await request<T>(path, undefined, payload); done?.(data); set({busy:false,message:'Request accepted'}) }
    catch(e) { set({busy:false,error:e instanceof Error ? e.message : 'Request failed'}) }
  }
  return {...state, run}
}
export function ActionNotice({ error, message }: { error?: string; message?: string }) {
  return error ? <p role="alert" className="notice error">{error}</p> : message ? <p role="status" className="notice">{message}</p> : null
}
export function LiveMonitor({refresh}:{refresh:number}) {
  const scenarios = useQuery<string[]>('/simulation/scenarios')
  const op = useQuery<Operation>('/simulation/status',refresh)
  const runs = useQuery<Run[]>('/simulation/runs',refresh)
  const [selected,setSelected] = useState('')
  const [scenario,setScenario] = useState('natural')
  const [size,setSize] = useState('500')
  const [pause,setPause] = useState('0.35')
  const [adaptive,setAdaptive] = useState(false)
  const [offset,setOffset] = useState(0)
  const [version,setVersion] = useState('')
  const [batch,setBatch] = useState('')
  const [prediction,setPrediction] = useState<Selective>()
  const action=useAction(), scoring=useAction()
  const active = Boolean(op.data && ['queued','running'].includes(op.data.status))
  const run = selected || op.data?.progress?.run || runs.data?.[0]?.id
  const filter = run ? '/predictions?run='+run+'&offset='+offset+(version ? '&version='+encodeURIComponent(version) : '')+(batch ? '&batch='+encodeURIComponent(batch) : '') : null
  const rows = useQuery<Page<Pred>>(filter,refresh)
  const risk = useQuery<Risk | null>('/uncertainty/metrics')
  const defaultRisk = risk.data?.risk_coverage.find(x => x.margin===risk.data?.margin)
  const rawRisk = risk.data?.risk_coverage.find(x=>x.margin===0)
  const pct = (x:number|undefined)=>x==null?'Unavailable':fmt(x*100,1)+'%'
  function start() {
    if (adaptive && !window.confirm('Adaptive replay can update the local champion after validation. Start?')) return
    void action.run('/simulation/start',{scenario,batch_size:Number(size),pause:Number(pause),adaptive},()=>{setSelected('');setOffset(0);op.refresh();runs.refresh()})
  }
  return <>
    <Panel title="Replay Control" description="Simulated input from approved historical partitions.">
      <QueryState {...scenarios} retry={scenarios.refresh}><div className="control-row">
        <Select label="Scenario" value={scenario} onChange={setScenario} options={(scenarios.data??[]).map(x=>({value:x,label:label(x)}))}/>
        <Select label="Batch size" value={size} onChange={setSize} options={['100','250','500','1000','2000'].map(x=>({value:x,label:x}))}/>
        <Select label="Seconds between batches" value={pause} onChange={setPause} options={['0','0.35','1','3'].map(x=>({value:x,label:x}))}/>
        <label className="check"><input type="checkbox" checked={adaptive} onChange={e=>setAdaptive(e.target.checked)}/>Adaptive</label>
        <button className="primary" disabled={active || action.busy || !scenarios.data} onClick={start}>Start replay</button><button disabled={!active || action.busy} onClick={()=>void action.run('/simulation/stop',{},()=>op.refresh())}>Stop</button>
      </div></QueryState>
      <QueryState {...op} retry={op.refresh}><div className="progress-row"><Badge value={op.data?.status ?? 'idle'} positive={active}/>{op.data?.progress ? <><progress max={op.data.progress.expected} value={op.data.progress.batches}/><span>{op.data.progress.batches} / {op.data.progress.expected} batches</span></> : <span>{op.data?.error ?? 'No active replay progress'}</span>}</div></QueryState>
      <ActionNotice {...action}/>
    </Panel>
    <Panel title="Prediction Records" description="Observed outcomes appear after their configured label delay.">
      <QueryState {...runs} retry={runs.refresh}><div className="control-row"><Select label="Simulation run" value={selected} onChange={x=>{setSelected(x);setOffset(0)}} options={[{value:'',label:'Latest replay'},...(runs.data??[]).map(x=>({value:x.id,label:label(x.scenario)+' · '+x.id.slice(0,8)}))]}/>
      <label className="field">Model version<input value={version} onChange={e=>{setVersion(e.target.value);setOffset(0)}} placeholder="Any"/></label>
      <label className="field">Batch<input type="number" min="1" value={batch} onChange={e=>{setBatch(e.target.value);setOffset(0)}} placeholder="Any"/></label></div></QueryState>
      <QueryState {...rows} retry={rows.refresh}><Table heads={['Record','Batch','Model','Score','Class','Threshold','Batch ms','Outcome','Correct']} rows={(rows.data?.items??[]).map(x=>[x.record,x.cohort,'v'+x.version,fmt(x.score),x.class,fmt(x.threshold),fmt(x.latency_ms,2),x.target ?? 'Waiting',x.target == null ? '—' : x.target===x.class ? 'Yes' : 'No'])}/></QueryState>
      <div className="control-row paginate"><button disabled={!offset} onClick={()=>setOffset(x=>Math.max(0,x-25))}>Previous</button><span>Offset {offset}</span><button disabled={(rows.data?.items.length??0)<25} onClick={()=>setOffset(x=>x+25)}>Next</button></div>
    </Panel>
    <div className="two-col"><Panel title="Selective Classification" description="Experimental, opt-in evaluation. The original binary decision stays separate.">
      <FeatureForm busy={scoring.busy} action="Evaluate observation" onSubmit={(record:RecordInput)=>void scoring.run<Selective>('/uncertainty/evaluate',record,setPrediction)}/><ActionNotice {...scoring}/>
      {prediction && <dl className="facts"><dt>Selective decision</dt><dd>{prediction.decision}</dd><dt>Original class</dt><dd>{prediction.original_class}</dd><dt>Raw score / threshold</dt><dd>{fmt(prediction.raw_score)} / {fmt(prediction.threshold)}</dd><dt>Calibration status</dt><dd>{label(prediction.calibration_status)}</dd><dt>Distance / entropy</dt><dd>{fmt(prediction.distance)} / {fmt(prediction.entropy_nats)}</dd><dt>Reason</dt><dd>{prediction.reason ? label(prediction.reason) : 'Decision accepted'}</dd></dl>}
    </Panel><Panel title="Risk–Coverage" description="Previously observed validation data">
      <QueryState {...risk} retry={risk.refresh}>{risk.data ? <><p>Accepted error was {pct(defaultRisk?.selective.risk)} versus {pct(rawRisk?.selective.risk)} at full coverage. The tested default policy did not improve reliability.</p><p className="muted">Coverage {pct(defaultRisk?.selective.coverage)} · {defaultRisk?.selective.abstained} abstentions · class coverage {pct(defaultRisk?.selective.class_coverage['0'])} / {pct(defaultRisk?.selective.class_coverage['1'])}</p><Trend x="coverage" data={risk.data.risk_coverage.map(r=>({coverage:+r.selective.coverage.toFixed(3),selective:r.selective.risk,random:r.random.risk}))} series={[{key:'selective',name:'Selective error'},{key:'random',name:'Random baseline'}]}/></>:<Empty/>}</QueryState>
    </Panel></div>
    <Panel title="Calibration Diagnostics" description="Exploratory probability mappings do not change the serving model."><QueryState {...risk} retry={risk.refresh}><Table heads={['Method','Brier','Expected calibration error']} rows={Object.entries(risk.data?.calibration??{}).map(([name,v])=>[label(name),fmt(v.brier),fmt(v.ece)])}/>{risk.data?.calibration.raw && <Trend x="score" data={risk.data.calibration.raw.curve.map(b=>({score:+b.mean_score.toFixed(3),observed:b.event_rate,ideal:b.mean_score}))} series={[{key:'observed',name:'Observed fraction'},{key:'ideal',name:'Ideal calibration'}]}/>}</QueryState></Panel>
  </>
}
