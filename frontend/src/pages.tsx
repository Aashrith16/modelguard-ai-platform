import { publicDemo, repository } from './demo/mode'
import { examples } from './demo/provider'
import { Database, ShieldCheck } from 'lucide-react'
import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, Legend, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { featureName, fmt, label, percent, useQuery } from './api'
import type { EventRow, History, Metrics, Model, Operation, Page, RegistryContext, Row, Run } from './api'
import { ActionNotice, EventTable, useAction } from './operations'
import { Badge, Empty, emerald, FeatureForm, Panel, QueryState, Select, silver, Table, tooltip, Trend } from './ui'

type Stats={status:string;psi?:number;ks?:number;p_adjusted?:number;js?:number;reference_counts?:number[];incoming_counts?:number[];edges?:number[];reference?: Record<string,number>;incoming?: Record<string,number>;reference_n?:number;incoming_n?:number}
type DriftBatch={sequence:number;scenario:string;payload:{reference_id?:string;model_version?:string;valid:number;drift:{status:string;features:Record<string,Stats>}}}
type Diagnostic={scenario:string;reference:string;model_version:string;performance:{status:string;metrics?:Metrics};features:{feature:string;summary:string;action:string;importance_rank:number|null;thresholds:Record<string,number>;contributions:{bin?:[number|null,number|null];category?:string;change_pp:number;psi?:number;js?:number;unseen?:boolean;absent?:boolean}[];distributions:{mean_change?:number;median_change?:number;quantile_changes?:number[]}}[]}
function binLabel(lower: number | null, upper: number | null) {
  const number = (value: number) => value.toLocaleString(undefined,{maximumFractionDigits:4})
  if (lower == null) return upper == null ? 'All values' : 'Below '+number(upper)
  return upper == null ? number(lower)+' and above' : number(lower)+' to below '+number(upper)
}
function Bars({rows,keys,x='name', shares=false}:{rows:Row[];keys:{key:string;name:string}[];x?:string;shares?:boolean}) {
  if(!rows.length) return <Empty/>
  return <div className="chart" role="img" aria-label={keys.map(k=>k.name).join(' and ')+' distribution'}><ResponsiveContainer width="100%" height="100%"><BarChart data={rows}>
    <CartesianGrid vertical={false} stroke="#303032" strokeDasharray="3 4"/><XAxis dataKey={x} stroke={silver} tick={{fontSize:11}} minTickGap={14} interval="preserveStartEnd"/><YAxis stroke={silver} width={54} tickFormatter={shares ? v=>percent(v/100) : v=>fmt(v,3)}/><Tooltip contentStyle={tooltip} formatter={v=>typeof v === "number" ? (shares ? percent(v/100) : fmt(v,4)) : v}/><Legend/>{keys.map((k,i)=><Bar key={k.key} name={k.name} dataKey={k.key} fill={i?emerald:silver} isAnimationActive={false}/>)}
  </BarChart></ResponsiveContainer></div>
}
export function Drift({refresh}:{refresh:number}) {
  const runs=useQuery<Run[]>('/simulation/runs',refresh*2)
  const [chosen,setChosen]=useState(''), [batch,setBatch]=useState(''), [feature,setFeature]=useState('')
  const run=chosen || runs.data?.find(r=>r.scenario==='gradual')?.id || runs.data?.[0]?.id
  const history=useQuery<History[]>(run?'/monitoring/history?run='+run:null,refresh)
  const current=useQuery<DriftBatch|null>(run?'/drift/features?run='+run+(batch?'&batch='+batch:''):null,refresh)
  const selected=current.data
  const features=selected?.payload.drift.features??{}
  const name=feature && features[feature] ? feature : Object.keys(features).find(k=>features[k].status==='drift') ?? Object.keys(features)[0]
  const detail=useQuery<Stats>(run&&selected&&name?'/drift/distributions/'+encodeURIComponent(name)+'?run='+run+'&batch='+selected.sequence:null,refresh*2)
  const diagnostics=useQuery<Diagnostic>(run&&selected?'/drift/diagnostics?run='+run+'&batch='+selected.sequence:null,refresh*2)
  const trend=useQuery<(Stats & {sequence:number})[]>(run&&name?'/drift/history?run='+run+'&feature='+encodeURIComponent(name):null,refresh*2)
  const currentDetail=detail.data
  const evidence=diagnostics.data?.features.find(s=>s.feature===name)
  const chart = currentDetail?.reference_counts ? currentDetail.reference_counts.map((r,i)=>({name:currentDetail.edges?.[i] == null ? 'Upper tail' : '≤ '+fmt(currentDetail.edges[i],1),reference:100*r/currentDetail.reference_counts!.reduce((a,b)=>a+b,0),incoming:100*currentDetail.incoming_counts![i]/currentDetail.incoming_counts!.reduce((a,b)=>a+b,0)})) :
    currentDetail ? [...new Set([...Object.keys(currentDetail.reference??{}),...Object.keys(currentDetail.incoming??{})])].map(k=>({name:k,reference:100*(currentDetail.reference?.[k]??0)/currentDetail.reference_n!,incoming:100*(currentDetail.incoming?.[k]??0)/currentDetail.incoming_n!})) : []
  return <>
    <Panel title="Replay and Reference"><QueryState {...runs} retry={runs.refresh}><div className="control-row"><Select label="Replay run" value={run??''} onChange={v=>{setChosen(v);setBatch('');setFeature('')}} options={(runs.data??[]).map(r=>({value:r.id,label:label(r.scenario)+' · '+r.id.slice(0,8)}))}/><Select label="Batch" value={batch} onChange={setBatch} options={[{value:'',label:'Latest'},...(history.data??[]).map(r=>({value:String(r.sequence),label:'Batch '+r.sequence}))]}/></div></QueryState>
      <QueryState {...current} retry={current.refresh}>{selected ? <div className="control-row"><Badge value={selected.payload.drift.status}/><span>{Object.keys(features).length} monitored · {Object.values(features).filter(x=>x.status==='drift').length} drifted · {selected.payload.valid} valid records</span></div> : <Empty/>}</QueryState></Panel>
    <div className="two-col drift-grid">
      <Panel title="Feature Statistics" description="PSI, KS and categorical divergence use separate scales"><QueryState {...current} retry={current.refresh}><Table heads={['Feature','Status','PSI','KS','Adjusted p','Divergence']} rows={Object.entries(features).map(([key,v])=>[<button className="plain" onClick={()=>setFeature(key)} title={key}>{featureName(key)}</button>,<Badge value={v.status}/>,...([v.psi,v.ks,v.p_adjusted,v.js].map(value=>value==null?<span title="Unavailable for this test">—</span>:(value > 0 && value < 0.0001 ? '<0.0001' : fmt(value,4))))])}/></QueryState></Panel>
      <Panel title="Distribution Explorer" description="Reference and incoming shares by fixed bin or category">
        <Select label="Feature" value={name??''} onChange={setFeature} options={Object.keys(features).map(k=>({value:k,label:featureName(k)}))}/>
        {name==='pdays' && <p className="muted">999 is the dataset sentinel for no previous contact.</p>}
        <QueryState {...detail} retry={detail.refresh}><Bars shares rows={chart} keys={[{key:'reference',name:'Reference %'},{key:'incoming',name:'Incoming %'}]}/></QueryState>
      </Panel>
    </div>
    <Panel title="Drift Contributors" description={selected?.scenario==='natural'?'Natural observations. The underlying cause remains unknown.':'Controlled replay when a synthetic scenario is selected.'}>
      <QueryState {...diagnostics} retry={diagnostics.refresh}>{evidence ? <><p>{evidence.summary}</p><p>{evidence.action}</p><p className="muted">Reference {diagnostics.data?.reference.slice(0,12)} · Model v{diagnostics.data?.model_version} · {Object.entries(evidence.thresholds).map(([k,v])=>label(k)+' '+fmt(v,4)).join(' · ')}</p>
        <Table heads={['Bin or category','Change, pp','Contribution','Category context']} rows={evidence.contributions.slice(0,10).map(r=>[r.category??(r.bin ? binLabel(...r.bin) : '—'),fmt(r.change_pp,2),fmt(r.psi??r.js),r.unseen?'Previously unseen':r.absent?'Absent':'—'])}/>
        {evidence.distributions.quantile_changes && <p className="muted">Quantile changes {evidence.distributions.quantile_changes.map(x=>fmt(x,2)).join(' · ')}</p>}
        <p>{diagnostics.data?.performance.status==='eligible'?'Cohort F1 '+fmt(diagnostics.data.performance.metrics?.f1):'Performance impact remains unverified at this sequence.'}</p>
      </>:<Empty>No alert contributions for the selected feature and batch</Empty>}</QueryState>
    </Panel>
    <Panel title="Feature Drift History"><QueryState {...trend} retry={trend.refresh}><Trend data={(trend.data??[]).map(x=>({sequence:x.sequence,value:x.psi??x.js}))} series={[{key:'value',name:currentDetail?.psi==null?'Jensen–Shannon divergence':'PSI'}]}/></QueryState></Panel>
  </>
}

function ModelRows({models}:{models:Model[]}) {
  return <Table heads={['Version','Algorithm','Evaluation F1','AP','Balanced accuracy','Threshold','Lifecycle']} rows={models.map(m=>['v'+m.version,label(m.algorithm),fmt(m.validation?.f1),fmt(m.validation?.average_precision),fmt(m.validation?.balanced_accuracy),fmt(m.threshold),<Badge value={m.active?'champion':m.status??'registered'} positive={m.active}/>])}/>
}
export function Registry({refresh}:{refresh:number}) {
  const models=useQuery<Model[]>('/models',refresh)
  const context=useQuery<RegistryContext>('/models/context',refresh)
  const overview=useQuery<{lifecycle:{id:string;action:string;previous:string;target:string;status:string;created:string;reason:string}[]}>('/overview',refresh*2)
  const op=useQuery<Operation>('/simulation/status',refresh)
  const [version,setVersion]=useState(''),[comparison,setComparison]=useState(''),[reason,setReason]=useState(''),[confirm,setConfirm]=useState(false)
  const action=useAction()
  const selected=models.data?.find(m=>m.version===version)??models.data?.find(m=>m.active)
  const detail=useQuery<Model>(selected?'/models/'+selected.version:null)
  const chosen=models.data?.find(m=>m.version===comparison)
  const busy=Boolean(op.data && ['queued','running'].includes(op.data.status))
  return <>
    <Panel title="Registered Models" icon={<Database/>} description="Version numbers are local to this registry. Evaluation windows vary by version.">
      <QueryState {...context} retry={context.refresh}>{context.data && <p className="muted">
        {context.data.environment === 'Docker' ? 'Docker-native registry' : context.data.environment+' registry'} · {context.data.registry} · Champion alias v{context.data.alias_version} {publicDemo ? ' · Recorded registry' : ' · Serving v'+context.data.serving_version}
        {context.data.lifecycle_version && ' · Lifecycle v'+context.data.lifecycle_version}
        {!publicDemo && (context.data.alias_version !== context.data.serving_version || (context.data.lifecycle_version && context.data.alias_version !== context.data.lifecycle_version)) && <strong role="alert"> · Registry and serving state differ</strong>}
      </p>}</QueryState><QueryState {...models} retry={models.refresh}><ModelRows models={models.data??[]}/></QueryState></Panel>
    <div className="two-col"><Panel title="Version Details"><QueryState {...models} retry={models.refresh}>
      <Select label="Inspect version" value={selected?.version??''} onChange={v=>{setVersion(v);setConfirm(false)}} options={(models.data??[]).map(m=>({value:m.version,label:'Version '+m.version}))}/>
      {selected ? <><dl className="facts"><dt>Algorithm</dt><dd>{label(selected.algorithm)}</dd><dt>Threshold</dt><dd>{selected.threshold}</dd><dt>Registered</dt><dd>{new Date(selected.created).toLocaleString()}</dd><dt>Run</dt><dd>{selected.run_id}</dd><dt>Artifact</dt><dd>{detail.loading?'Checking…':label(detail.data?.artifact_status??'unavailable')}</dd><dt>Serving contract</dt><dd>{selected.features.join(', ')}</dd><dt>Rollback eligibility</dt><dd>{selected.rollback_eligible?'Previously approved':'Unavailable for this version'}</dd>{selected.rejection_reasons&&<><dt>Rejection evidence</dt><dd>{Array.isArray(selected.rejection_reasons)?selected.rejection_reasons.map(label).join(', '):selected.rejection_reasons}</dd></>}</dl>
      <details><summary>Evaluation and feature lineage</summary><pre>{JSON.stringify(selected.lineage,null,2)}</pre></details></>:<Empty/>}</QueryState>
    </Panel><Panel title="Compare Versions" description="Each row is from its own recorded evaluation population.">
      <Select label="Comparison version" value={comparison} onChange={setComparison} options={[{value:'',label:'Choose a version'},...(models.data??[]).map(m=>({value:m.version,label:'Version '+m.version}))]}/>
      {selected&&chosen?<ModelRows models={[selected,chosen]}/>:<Empty>Choose a comparison model</Empty>}
    </Panel></div>
    <Panel title="Controlled Rollback" description="Only an approved compatible version may be restored.">{publicDemo ? <p>Rollback is available in the full local Docker application.</p> : <><div className="control-row"><label className="field grow">Reason<input value={reason} onChange={e=>setReason(e.target.value)} maxLength={500}/></label><button disabled={!selected?.rollback_eligible||!reason.trim()||busy||action.busy} onClick={()=>setConfirm(true)}>Review rollback</button></div>
      {confirm&&selected&&<div className="confirmation" role="alertdialog" aria-label="Confirm model rollback"><p>Restore version {selected.version}? The registry will verify compatibility before switching.</p><button className="primary" onClick={()=>{void action.run('/models/'+selected.version+'/rollback',{reason,confirm:true},()=>{op.refresh();models.refresh();setConfirm(false)})}}>Confirm rollback</button><button onClick={()=>setConfirm(false)}>Cancel</button></div>}
      <ActionNotice {...action}/>{op.data?.kind==='rollback'&&<Badge value={op.data.status}/>}</>}</Panel>
    <Panel title="Lifecycle History"><QueryState {...overview} retry={overview.refresh}><Table heads={['Action','Previous','Target','Status','Reason']} rows={(overview.data?.lifecycle??[]).map(x=>[label(x.action),x.previous,x.target,label(x.status),x.reason])}/></QueryState></Panel>
  </>
}

type Job={id:string;run:string;sequence:number;status:string;payload:{algorithm:string;duration_seconds:number;champion_version:string;candidate_version:string;reason?:string[]|string;windows?:Record<string,{rows:number}>;comparison?:{champion:Metrics;candidate:Metrics;baselines:{majority:Metrics;always_positive:Metrics};gates:Record<string,boolean>;differences:Record<string,number>}}}
type Shadow={id:string;candidate:string;champion:string;status:string;result:{predictions:number;labels:number;overall_coverage:number;agreement:number;disagreement:number;shadow_overhead_ms:number;champion?:Metrics;shadow?:Metrics;gates?:Record<string,boolean>}|null}
export function Retraining({refresh}:{refresh:number}) {
  const runs=useQuery<Run[]>('/simulation/runs',refresh)
  const jobs=useQuery<Job[]>('/retraining/jobs',refresh)
  const shadow=useQuery<Shadow[]>('/shadow/sessions',refresh)
  const models=useQuery<Model[]>('/models',refresh*2)
  const op=useQuery<Operation>('/simulation/status',refresh)
  const [runID,setRun]=useState(''),[jobID,setJob]=useState(''),[shadowID,setShadow]=useState(''),[candidate,setCandidate]=useState('')
  const action=useAction()
  const run=runs.data?.find(r=>r.id===runID)??runs.data?.[0]
  const eligibility=useQuery<{decision:string;evidence:Row}>(run?.batches?'/retraining/eligibility?manual=true&run='+run.id+'&sequence='+run.batches:null,refresh)
  const selected=jobs.data?.find(j=>j.id===jobID)??jobs.data?.[0]
  const session=shadow.data?.find(s=>s.id===shadowID)??shadow.data?.[0]
  const busy=Boolean(op.data&&['queued','running'].includes(op.data.status))
  const compare=selected?.payload.comparison
  const update=()=>{op.refresh();jobs.refresh();shadow.refresh();eligibility.refresh()}
  return <>
    <Panel title="Retraining Eligibility"><QueryState {...runs} retry={runs.refresh}><Select label="Replay run" value={run?.id??''} onChange={setRun} options={(runs.data??[]).map(r=>({value:r.id,label:label(r.scenario)+' · '+r.id.slice(0,8)}))}/></QueryState><QueryState {...eligibility} retry={eligibility.refresh}>{eligibility.data?<><Badge value={eligibility.data.decision}/><details><summary>Policy evidence</summary><pre>{JSON.stringify(eligibility.data.evidence,null,2)}</pre></details></>:<Empty/>}</QueryState>
    <button className="primary" disabled={publicDemo||busy||action.busy||eligibility.data?.decision!=='ELIGIBLE'} onClick={()=>{if(run&&window.confirm('Request retraining for this eligible replay batch?'))void action.run('/retraining/trigger',{run:run.id,sequence:run.batches},update)}}>Request retraining</button>{publicDemo && <p>Retraining and promotion require the full local application.</p>}<ActionNotice {...action}/>{op.data?.kind === 'retraining' && <Badge value={op.data.status}/>}</Panel>
    <Panel title="Retraining Jobs"><QueryState {...jobs} retry={jobs.refresh}><Table heads={['Job','Batch','Algorithm','Fit rows','Evaluation rows','Duration','Status']} rows={(jobs.data??[]).map(j=>[<button className="plain" onClick={()=>setJob(j.id)}>{j.id.slice(0,8)}</button>,j.sequence,label(j.payload.algorithm??'unavailable'),j.payload.windows?.train.rows??'—',j.payload.windows?.evaluation.rows??'—',j.payload.duration_seconds == null ? '—' : fmt(j.payload.duration_seconds,2)+' s',<Badge value={j.status}/>])}/></QueryState></Panel>
    <Panel title="Champion–Challenger Gates" description={selected?'Job '+selected.id.slice(0,8):undefined}>{compare && selected ? <><Table heads={['Role','F1','AP','Balanced accuracy']} rows={Object.entries({['Champion v'+selected.payload.champion_version]:compare.champion,['Candidate v'+selected.payload.candidate_version]:compare.candidate,'Majority':compare.baselines.majority,'Always positive':compare.baselines.always_positive}).map(([s,m])=>[s,fmt(m?.f1),fmt(m?.average_precision),fmt(m?.balanced_accuracy)])}/>
      <div className="gate-list">{Object.entries(compare.gates).map(([key,value])=><span key={key}>{label(key)} <Badge value={value?'pass':'fail'} positive={value}/></span>)}</div>
      <p className="muted">Candidate minus champion {Object.entries(compare.differences).map(([key,value])=>label(key)+' '+fmt(value)).join(' · ')}</p></>:<Empty>No recorded candidate comparison</Empty>}</Panel>
    <Panel title="Shadow Deployment" description={publicDemo ? "Recorded sessions. Starting a shadow job requires the full local application." : "Shadows score separately. Production stays with the active champion."}>
      {!publicDemo && <div className="control-row"><Select label="Archived candidate" value={candidate} onChange={setCandidate} options={[{value:'',label:'Select an eligible version'},...(models.data??[]).filter(m=>m.status==='ARCHIVED').map(m=>({value:m.version,label:'Version '+m.version}))]}/><button className="primary" disabled={!candidate||busy||action.busy} onClick={()=>void action.run('/shadow/start',{version:Number(candidate)},update)}>Start diagnostic shadow</button><button disabled={action.busy||!busy||op.data?.kind!=='shadow'} onClick={()=>void action.run('/shadow/cancel',{},update)}>Cancel shadow</button></div>}<ActionNotice {...action}/>
      <QueryState {...shadow} retry={shadow.refresh}><Select label="Session" value={session?.id??''} onChange={setShadow} options={(shadow.data??[]).map(s=>({value:s.id,label:'v'+s.candidate+' · '+s.id.slice(0,8)+' · '+label(s.status)}))}/>
      {session?<><Badge value={session.status}/><dl className="facts"><dt>Champion / shadow</dt><dd>{session.champion} / {session.candidate}</dd><dt>Predictions / matched labels</dt><dd>{session.result?.predictions??'—'} / {session.result?.labels??'—'}</dd><dt>Overall coverage</dt><dd>{percent(session.result?.overall_coverage)}</dd><dt>Agreement / disagreement</dt><dd>{percent(session.result?.agreement)} / {percent(session.result?.disagreement)}</dd><dt>Additional batch latency</dt><dd>{session.result?.shadow_overhead_ms == null ? "—" : fmt(session.result.shadow_overhead_ms,2)+" ms"}</dd><dt>Champion / shadow F1</dt><dd>{fmt(session.result?.champion?.f1)} / {fmt(session.result?.shadow?.f1)}</dd></dl>
      <div className="gate-list">{Object.entries(session.result?.gates??{}).map(([key,value])=><span key={key}>{label(key)} <Badge value={value?'pass':'fail'} positive={value}/></span>)}</div></>:<Empty/>}</QueryState>
    </Panel>
  </>
}
type Global={version:string;method:string;scale:string;background:number;observations:number;ranking:{feature:string;mean_absolute:number;mean_signed:number}[]}
type Local={version:string;method:string;scale:string;score:number;class:number;threshold:number;base:number;duration_ms:number;contributions:{feature:string;value?:string|number;contribution:number}[]}
export function Explain() {
  const models=useQuery<Pick<Model,'version'|'algorithm'|'features'>[]>('/explanations/models')
  const [version,setVersion]=useState(''),[other,setOther]=useState(''),[result,setResult]=useState<Local>()
  const [example,setExample]=useState('0')
  const active=version||models.data?.[0]?.version
  const shown: Local | undefined = publicDemo ? examples[Number(example)] : result
  const global=useQuery<Global|null>(active?'/explanations/global?version='+active:null)
  const comparison=useQuery<Global|null>(other?'/explanations/global?version='+other:null)
  const action=useAction()
  return <>
    <Panel title="Local Explanation" description={publicDemo ? "Recorded development explanations with original inputs withheld. Live SHAP requires Docker." : "The model output scale is shown with every attribution."}>
      <QueryState {...models} retry={models.refresh}><Select label="Registered version" value={active??''} onChange={v=>{setVersion(v);setResult(undefined)}} options={(models.data??[]).map(m=>({value:m.version,label:'Version '+m.version+' · '+label(m.algorithm)}))}/></QueryState>
      {publicDemo ? <Select label="Recorded explanation" value={example} onChange={setExample}
        options={examples.map((item,i)=>({value:String(i),label:'Example '+(i+1)+' · v'+item.version}))}/> : active ? <FeatureForm busy={action.busy} action="Generate SHAP explanation" onSubmit={record=>void action.run<Local>('/explanations/local',{version:Number(active),record},setResult)}/>:<Empty/>}
      <ActionNotice {...action}/>
      {shown&&(publicDemo||shown.version===active)&&<><p>{shown.method} · {label(shown.scale)} · class {shown.class} · score {fmt(shown.score)} · threshold {fmt(shown.threshold)} · base {fmt(shown.base)}{publicDemo ? ' · Recorded example' : ' · '+fmt(shown.duration_ms,2)+' ms'}</p>
      <div className="chart tall" role="img" aria-label="Signed local SHAP contribution chart"><ResponsiveContainer width="100%" height="100%"><BarChart data={shown.contributions} layout="vertical"><XAxis type="number" stroke={silver} tickFormatter={v=>fmt(v,3)}/><YAxis type="category" dataKey="feature" width={124} stroke={silver} tickFormatter={featureName}/><Tooltip contentStyle={tooltip} formatter={v=>typeof v === "number" ? fmt(v,4) : v}/><ReferenceLine x={0} stroke={silver}/><Bar dataKey="contribution" isAnimationActive={false}>{shown.contributions.map(r=><Cell key={r.feature} fill={r.contribution>0?emerald:silver}/>)}</Bar></BarChart></ResponsiveContainer></div>
      <Table heads={publicDemo ? ['Feature','Signed contribution'] : ['Feature','Input','Signed contribution']} rows={shown.contributions.map(r=>publicDemo ? [featureName(r.feature),fmt(r.contribution,4)] : [featureName(r.feature),r.feature==="pdays" && r.value===999 ? "999 (no previous contact)" : r.value,fmt(r.contribution,4)])}/></>}
    </Panel>
    <Panel title="Global Feature Importance" description="Saved development explanations use bounded samples."><Select label="Compare with version" value={other} onChange={setOther} options={[{value:'',label:'No comparison'},...(models.data??[]).map(m=>({value:m.version,label:'Version '+m.version}))]}/>
    <QueryState {...global} retry={global.refresh}>{global.data ? <><p className="muted">{global.data.method} · {label(global.data.scale)} · {global.data.observations} explained · {global.data.background} background records</p><Bars rows={global.data.ranking.map(r=>({name:r.feature,primary:r.mean_absolute,other:comparison.data?.ranking.find(x=>x.feature===r.feature)?.mean_absolute}))} keys={[{key:'primary',name:'Version '+active},...(comparison.data?[{key:'other',name:'Version '+other}]:[])]}/><Table heads={['Feature','Mean absolute','Mean signed']} rows={global.data.ranking.map(r=>[r.feature,fmt(r.mean_absolute,4),fmt(r.mean_signed,4)])}/></>:<Empty>No saved global explanation for this version</Empty>}</QueryState>
    {other && <QueryState {...comparison} retry={comparison.refresh}>{comparison.data===null&&<Empty>No saved comparison explanation</Empty>}</QueryState>}
    </Panel>
  </>
}
type System={services:Record<string,string>;status:string;operation:Operation;uptime_seconds:number;api_ms:number|null;prediction_batch_ms:number|null;active_jobs:number;memory_bytes:number;cpu:string;logical_cpus:number;database_bytes:number|null}
export function Health({refresh}:{refresh:number}) {
  const health=useQuery<System>(publicDemo ? null : '/system/health',refresh)
  const events=useQuery<Page<EventRow>>('/events?limit=25',refresh)
  const data=health.data
  if (publicDemo) return <>
    <Panel title="Static Demo Availability" icon={<ShieldCheck/>} description="This page and recorded evidence loaded in your browser.">
      <p>The public build contains static assets. Local backend services are outside this deployment.</p>
      <p><a href={repository+'/actions'}>Hosted CI results</a> · <a href={repository+'/blob/main/docs/UI_POLISH_REPORT.md'}>Historical Windows, Linux and browser test results</a></p>
    </Panel>
    <Panel title="Recorded Operational Events"><QueryState {...events} retry={events.refresh}><EventTable items={events.data?.items??[]}/></QueryState></Panel>
  </>
  return <><Panel title="Local Services" icon={<ShieldCheck/>} description="Infrastructure checks measure availability. Predictive quality is reported on labeled cohorts in Overview."><QueryState {...health} retry={health.refresh}>
    <Table heads={['Service','Status']} rows={Object.entries(data?.services??{}).filter(([key])=>key!=="Worker").map(([key,value])=>[key,<Badge value={value} positive={['healthy','available','loaded','installed'].includes(value)}/>])}/>
    </QueryState></Panel><Panel title="Process Metrics"><QueryState {...health} retry={health.refresh}>{data&&<dl className="facts"><dt>Uptime</dt><dd>{fmt(data.uptime_seconds,0)} sec</dd><dt>Latest API request</dt><dd>{fmt(data.api_ms,2)} ms</dd><dt>Latest prediction batch</dt><dd>{data.prediction_batch_ms==null?'Unavailable':fmt(data.prediction_batch_ms,2)+' ms'}</dd><dt>Process memory</dt><dd>{fmt(data.memory_bytes/1048576,1)} MiB</dd><dt>CPU</dt><dd>{data.cpu||'Unavailable'} · {data.logical_cpus} logical CPUs</dd><dt>Database size</dt><dd>{data.database_bytes==null?'Unavailable':fmt(data.database_bytes/1048576,1)+' MiB'}</dd><dt>Current operation</dt><dd>{label(data.operation.status)} · {data.active_jobs} active</dd><dt>Latest worker error</dt><dd>{data.operation.error??'None reported'}</dd></dl>}</QueryState></Panel>
    <Panel title="Operational Events"><QueryState {...events} retry={events.refresh}><EventTable items={events.data?.items??[]}/></QueryState></Panel></>
}
