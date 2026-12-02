import './styles.css'
import { Activity, BarChart3, BrainCircuit, Database, House, Menu, RefreshCw, Server, ShieldCheck } from 'lucide-react'
import { createRoot } from 'react-dom/client'
import { useState } from 'react'
import { BrowserRouter, NavLink, Route, Routes, useLocation } from 'react-router-dom'
import { publicDemo } from './demo/mode'
import { RecordedReplay } from './demo/RecordedReplay'
import { useQuery } from './api'
import { Overview, LiveMonitor } from './operations'
import { Drift, Registry, Retraining, Explain, Health } from './pages'

const pages = [
  ['/', 'Overview', House, 'Operations Overview', 'Monitor drift, review model decisions, and track replay performance.'],
  ['/live', 'Live Monitor', Activity, 'Live Monitor', 'Historical replay, prediction records, and delayed outcomes.'],
  ['/drift', 'Drift Intelligence', BarChart3, 'Drift Intelligence', 'Inspect distribution changes and their strongest measured contributors.'],
  ['/models', 'Model Registry', Database, 'Model Registry', 'Explore registered models, lineage, and approved rollback targets.'],
  ['/retraining', 'Retraining', RefreshCw, 'Retraining', 'Review eligibility, challenger gates, and prospective shadow evidence.'],
  ['/explain', 'Explainable AI', BrainCircuit, 'Explainable AI', 'Inspect signed SHAP contributions from registered models.'],
  ['/health', 'System Health', Server, 'System Health', 'Inspect the local services and runtime measurements.'],
] as const

function App() {
  const location = useLocation()
  const [opened, setOpened] = useState(false)
  const [refresh, setRefresh] = useState(2500)
  const health = useQuery<{status: string}>(publicDemo ? null : '/system/health', 10000)
  const [, , , title, description] = pages.find(p => p[0] === location.pathname) ?? pages[0]
  return <div className="shell">
    <aside className={opened ? 'sidebar open' : 'sidebar'}>
      <NavLink to="/" className="brand" onClick={() => setOpened(false)}><ShieldCheck size={42} strokeWidth={1.55}/><span><strong>ModelGuard AI</strong><small>{publicDemo ? 'Public Demo' : 'MLOps Platform'}</small></span></NavLink>
      <nav aria-label="Main navigation">{pages.map(([url, name, Icon]) => <NavLink to={url} end key={url} onClick={() => setOpened(false)}><Icon size={21} strokeWidth={1.75}/>{name}</NavLink>)}</nav>
      <div className="side-footer"><span className={health.data?.status === 'healthy' ? 'dot live' : 'dot'}/>{publicDemo ? 'Recorded evidence' : health.error ? 'Backend unavailable' : health.data?.status === 'healthy' ? 'System operational' : health.data?.status === 'degraded' ? 'System degraded' : 'Checking services'}</div>
    </aside>
    <main><header className="top"><div><button className="menu" aria-label="Toggle navigation" aria-expanded={opened} onClick={() => setOpened(!opened)}><Menu size={22}/></button><h1>{title}</h1><p>{description}</p>{publicDemo && <p><strong>Public Demo</strong> · Explore recorded results from the local application.</p>}</div>{!publicDemo && <label className="refresh"><RefreshCw size={16}/><span>Refresh</span><select value={refresh} aria-label="Refresh interval" onChange={e => setRefresh(Number(e.target.value))}><option value={2500}>2.5 sec</option><option value={5000}>5 sec</option><option value={10000}>10 sec</option></select></label>}</header>
      <Routes><Route path="/" element={<Overview refresh={refresh}/>}/><Route path="/live" element={publicDemo ? <RecordedReplay/> : <LiveMonitor refresh={refresh}/>}/><Route path="/drift" element={<Drift refresh={refresh}/>}/><Route path="/models" element={<Registry refresh={refresh}/>}/><Route path="/retraining" element={<Retraining refresh={refresh}/>}/><Route path="/explain" element={<Explain/>}/><Route path="/health" element={<Health refresh={refresh}/>}/><Route path="*" element={<p>Page not found</p>}/></Routes>
    </main>
  </div>
}
createRoot(document.getElementById('root')!).render(<BrowserRouter><App/></BrowserRouter>)
