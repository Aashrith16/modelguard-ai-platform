import { useEffect, useState } from 'react'
import { fmt, label } from '../api'
import { Badge, Panel, Select, Table } from '../ui'
import { evidence } from './provider'

export function RecordedReplay() {
  const [index, setIndex] = useState(() => Math.max(0,
    evidence.runs.findIndex(item => item.run.scenario === 'natural')))
  const [position, setPosition] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState('1')
  const [version, setVersion] = useState('')
  const [onlyQualified, setOnlyQualified] = useState(false)
  const recording = evidence.runs[index]
  const batches = recording.batches
  const batch = batches[position]
  const versions = [...new Set(batches.map(row => row.payload.model_version).filter(Boolean))]
  const atEnd = position >= batches.length - 1
  useEffect(() => {
    if (!playing || atEnd) return
    const timer = setTimeout(() => setPosition(current => current + 1), 1000 / Number(speed))
    return () => clearTimeout(timer)
  }, [playing, atEnd, position, speed])
  return <>
    <Panel title="Recorded Replay" description="Play through previously recorded development batches. No new inference runs here.">
      <div className="control-row">
        <Select label="Recorded scenario" value={String(index)} onChange={value => {
          setIndex(Number(value)); setPosition(0); setPlaying(false); setVersion('')
        }} options={evidence.runs.map(({run}, i) => ({
          value: String(i), label: label(run.scenario)+(i===index?'':' · '+run.id.slice(0,8)),
        }))}/>
        <Select label="Playback speed" value={speed} onChange={setSpeed}
          options={['0.5','1','2','4'].map(x => ({value:x,label:x+'×'}))}/>
        <button className="primary" onClick={() => { if (atEnd) setPosition(0); setPlaying(true) }}
          disabled={playing && !atEnd}>Start playback</button>
        <button disabled={!playing || atEnd} onClick={() => setPlaying(false)}>Pause</button>
        <button onClick={() => {setPlaying(false);setPosition(0)}}>Stop</button>
      </div>
      <div className="progress-row">
        <Badge value={atEnd ? 'Complete' : playing ? 'Playing' : 'Paused'}/>
        <progress value={position+1} max={batches.length}/>
        <span aria-live="polite">Batch {batch.sequence} of {batches.length}</span>
      </div>
      <Select label="Recorded batch" value={String(position)} onChange={value => {
        setPosition(Number(value));setPlaying(false)
      }} options={batches.map((row,i) => ({value:String(i),label:'Batch '+row.sequence}))}/>
    </Panel>
    <Panel title="Recorded Prediction Summaries" description="Batch aggregates protect individual observation and label data.">
      <div className="control-row">
        <Select label="Recorded model" value={version} onChange={setVersion} options={[
          {value:'',label:'All versions'}, ...versions.flatMap(v => v ? [{value:v,label:'v'+v}] : []),
        ]}/>
        <label className="check"><input type="checkbox" checked={onlyQualified}
          onChange={e=>setOnlyQualified(e.target.checked)}/>With released measurements</label>
      </div>
      <Table heads={['Batch','Version','Predictions','Rejected inputs','Measurement']}
        rows={batches.slice(0,position+1)
          .filter(row => !version || row.payload.model_version === version)
          .filter(row => !onlyQualified || recording.history.find(h=>h.sequence===row.sequence)?.arrival != null)
          .map(row => [row.sequence,'v'+(row.payload.model_version??'—'),
            fmt(row.payload.valid-(row.payload.prediction_failures??0),0),fmt(row.payload.rejected,0),
            recording.history.find(h=>h.sequence===row.sequence)?.arrival != null ? 'Released' : 'Unavailable',
          ])}/>
    </Panel>
    <Panel title="Selective Classification" description="Manual scoring requires the full local application.">
      <p>The development experiment reported higher accepted error after abstention. See the project’s uncertainty evaluation for the recorded results.</p>
    </Panel>
  </>
}
