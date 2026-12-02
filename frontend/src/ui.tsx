import { AlertCircle, ChevronDown, LoaderCircle, Minus } from 'lucide-react'
import type { FormEvent, ReactNode } from 'react'
import { CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis, LineChart, Line, Legend } from 'recharts'
import type { RecordInput } from './api'
import { featureName, fmt, label, percent } from './api'

export const emerald = '#34D399'
export const silver = '#C0C0C0'
export const ink = '#08080A'
export function Panel({ title, description, icon, children, className = '' }: { title: string; description?: string; icon?: ReactNode; children: ReactNode; className?: string }) {
  return <section className={'panel ' + className}><div className="section-head">{icon}<div><h2>{title}</h2>{description && <p>{description}</p>}</div></div>{children}</section>
}
export function Empty({ children = 'No data available' }: { children?: ReactNode }) {
  return <div className="placeholder"><Minus size={18}/>{children}</div>
}
export function QueryState({ loading, error, retry, children }: { loading?: boolean; error?: string; retry?: () => void; children: ReactNode }) {
  if (loading) return <div className="placeholder" role="status"><LoaderCircle className="spin" size={18}/>Loading data…</div>
  if (error) return <div className="placeholder error" role="alert"><AlertCircle size={18}/><span>{error}</span>{retry && <button onClick={retry}>Retry</button>}</div>
  return children
}
export function Select({ label: title, value, onChange, options }: { label: string; value: string; onChange: (s: string) => void; options: {value: string; label: string}[] }) {
  return <label className="field"><span>{title}</span><span className="select"><select aria-label={title} value={value} onChange={e => onChange(e.target.value)}>{options.map(x => <option key={x.value} value={x.value}>{x.label}</option>)}</select><ChevronDown size={15}/></span></label>
}
export function Badge({ value, positive }: { value: string; positive?: boolean }) {
  return <span className={'badge' + (positive ? ' positive' : '')}>{label(value)}</span>
}
export function Table({ heads, rows }: { heads: string[]; rows: ReactNode[][] }) {
  if (!rows.length) return <Empty><span>No matching records</span></Empty>
  return <div className="table-scroll"><table><thead><tr>{heads.map(h => <th scope="col" key={h}>{h}</th>)}</tr></thead><tbody>{rows.map((row,i) => <tr key={i}>{row.map((value,j) => <td key={j}>{value}</td>)}</tr>)}</tbody></table></div>
}
export const tooltip = { background: '#08080A', color: '#C0C0C0', border: '1px solid #535355', borderRadius: 8 }
export function Trend({ data, series, x = 'sequence', marks, xLabel = 'Batch', yLabel, proportional = false }: { data: Record<string, unknown>[]; series: { key: string; name: string }[]; x?: string; marks?: ReactNode; xLabel?: string; yLabel?: string; proportional?: boolean }) {
  const numeric = x !== 'sequence'
  const format = proportional ? percent : (value: number | null | undefined) => fmt(value,3)
  if (!data.length) return <Empty><span>Waiting for eligible observations</span></Empty>
  return <div className="chart" role="img" aria-label={series.map(s => s.name).join(' and ') + ' trend'}><ResponsiveContainer width="100%" height="100%"><LineChart data={data} margin={{top: 15, right: 20, bottom: 10, left: yLabel ? 13 : 0}}>
    <CartesianGrid vertical={false} stroke="#29292B" strokeDasharray="3 4"/><XAxis dataKey={x} stroke={silver} tickLine={false} type={numeric ? 'number' : 'category'} domain={numeric ? [0,1] : undefined} tickFormatter={numeric ? percent : undefined} height={39} label={{value:xLabel,position:'insideBottom',offset:0,fill:silver}}/><YAxis stroke={silver} tickLine={false} width={48} tickFormatter={format} label={yLabel ? {value:yLabel,angle:-90,position:'insideLeft',fill:silver} : undefined}/><Tooltip contentStyle={tooltip} formatter={(value) => typeof value === 'number' ? format(value) : value} labelFormatter={value => numeric ? percent(Number(value)) : xLabel+' '+value}/><Legend/>
    {series.map((s,i) => <Line key={s.key} type="linear" connectNulls={false} dataKey={s.key} name={s.name} stroke={i === 0 ? emerald : silver} strokeDasharray={i ? '5 5' : undefined} strokeWidth={2} dot={{r: 2}} isAnimationActive={false}/>)}
    {marks}
  </LineChart></ResponsiveContainer></div>
}
const categories: Record<string,string[]> = {
  job: ['admin.','blue-collar','entrepreneur','housemaid','management','retired','self-employed','services','student','technician','unemployed','unknown'],
  marital: ['single','married','divorced','unknown'],
  education: ['basic.4y','basic.6y','basic.9y','high.school','illiterate','professional.course','university.degree','unknown'],
  default: ['no','yes','unknown'], housing: ['no','yes','unknown'], loan: ['no','yes','unknown'],
  poutcome: ['nonexistent','failure','success'],
}
export function FeatureForm({ onSubmit, busy, action }: { onSubmit: (record: RecordInput) => void; busy: boolean; action: string }) {
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const data = Object.fromEntries(new FormData(e.currentTarget))
    for (const key of ['age','pdays','previous']) data[key] = Number(data[key]) as unknown as string
    onSubmit(data as unknown as RecordInput)
  }
  return <form onSubmit={submit}><div className="form-grid">
    <label className="field">Age<input name="age" type="number" min="18" max="120" required placeholder="18–120"/></label>
    {Object.entries(categories).map(([name, values]) => <label key={name} className="field">{featureName(name)}<span className="select"><select name={name} required>{values.map(v => <option key={v}>{v}</option>)}</select><ChevronDown size={14}/></span></label>)}
    <label className="field">Days since previous contact<input name="pdays" type="number" min="0" defaultValue="999" required/><small>999 means no previous contact.</small></label>
    <label className="field">Previous contacts<input name="previous" type="number" min="0" defaultValue="0" required/></label>
  </div><button className="primary" disabled={busy}>{busy ? 'Working…' : action}</button></form>
}
