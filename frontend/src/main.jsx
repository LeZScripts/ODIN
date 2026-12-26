import {citations} from './citations.mjs'
import React, {useState, useEffect, useRef} from 'react'
import {createRoot} from 'react-dom/client'
import {ShieldCheck, PenLine, ChevronDown, Search, Activity as ActivityIcon, Plus, PanelLeft, ArrowUpRight, ArrowUp, Telescope, ChartNoAxesColumn, CodeXml, Network, Database, Check, Copy, History, LoaderCircle, Circle, CircleAlert} from 'lucide-react'
import Markdown from './Markdown'
import './style.css'

const examples = [
  [Telescope, 'Research', 'Find recent advances in small language models and cite sources.'],
  [ChartNoAxesColumn, 'Compare', 'Compare FastAPI and Django for a small AI application.'],
  [CodeXml, 'Build', 'Write a Python API for a task tracker with SQLite.']
]
const agents = {planner:'Planner',research:'Researcher',analysis:'Analyst',coding:'Coder',review:'Reviewer',writer:'Writer'}
const date = t => new Date(t).toLocaleString([], {month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'})
async function request(path, options) {
  const response = await fetch('/api'+path, options)
  if (!response.ok) throw Object.assign(Error('Request failed'), {status:response.status})
  return response.json()
}

function Mark(){return <img src="/odin.svg" alt="" />}

function Waves(){
  return <svg className="waves" aria-hidden="true" viewBox="0 0 1200 220" preserveAspectRatio="none">
    {Array.from({length:29},(_,i)=><path key={i} fill="none" stroke={i%5?'#287cff':'#39ceff'}
      strokeWidth={i%5?1:1.5} strokeDasharray="1 6" strokeLinecap="round"
      d={`M0 ${35+i*5} C240 ${260-i*8} 335 ${-65+i*10} 600 112 S950 ${260-i*10} 1200 ${35+i*5}`}/>)}
  </svg>
}

const roles={planner:Network,research:Telescope,analysis:ChartNoAxesColumn,coding:CodeXml,review:ShieldCheck,writer:PenLine}
function Activity({run}){
  const round=run.review?.revision_count
  const steps=[
    ['planner','Task plan',run.tasks.map(t=>t.task).join('\n'),run.stage==='planner'],
    ...run.tasks.map(t=>[t.agent,t.task,run.results.find(r=>r.task.id===t.id)?.output,run.current===t.id]),
    ['review',run.review?(run.review.approved?'Approved':'Changes requested'):'Check results',run.review?.feedback,run.stage==='review'],
    ['writer','Compose response',run.status==='completed'?run.answer:null,run.stage==='writer']
  ]
  return <section className="panel">
    <div className="row"><ActivityIcon/> Agent activity<small>{round ? `Revision ${round} · ` : null}{run.results.length} / {run.tasks.length} tasks</small></div>
    {steps.map(([role,title,output,current],i)=>{
      const Icon=roles[role]
      const active=current && run.status==='running'
      const flagged=role==='review' && run.review?.approved===false
      const Status=active?LoaderCircle:(current || flagged)?CircleAlert:output?Check:Circle
      return <details key={i+role} className={current?run.status:output?'completed':'pending'}>
        <summary><span className={'avatar '+role}><Icon/></span>
          <div><b>{agents[role]}</b><small>{active && round && run.current!=null ? "Revising · " : null}{title}</small></div><Status/><ChevronDown/></summary>
        <Markdown text={output?citations(output):(active?'Working…':run.status==='running'?'Waiting for previous steps…':'No output available.')}/>
      </details>
    })}
  </section>
}

export function Results({run,reuse}){
  const answer=React.useMemo(()=>run.answer?citations(run.answer):'', [run.answer])
  const [copy,setCopy]=useState('Copy')
  async function copyAnswer(){
    try{await navigator.clipboard.writeText(answer);setCopy('Copied')}
    catch{setCopy('Copy unavailable')}
    setTimeout(()=>setCopy('Copy'),2000)
  }
  return <div className="columns">
    <div>
      <div className="meta"><i className={run.status}/>{run.status} · {date(run.created_at)}</div>
      <h2>{run.query}</h2>
      <button className="link" onClick={()=>reuse(run.query)}>Edit and rerun <ArrowUpRight/></button>
      {run.error && <p className="error">{agents[run.stage]} · {run.error}</p>}
      {run.status==='running' && <div className="row working" role="status"><LoaderCircle/>{agents[run.stage]} is working…</div>}
      {run.answer && <article><div className="row"><Mark/>{run.error?'Partial draft':'Final response'}
        <button className="link" onClick={copyAnswer}><Copy/>{copy}</button></div>
        <Markdown text={answer}/></article>}
    </div>
    <Activity run={run}/>
  </div>
}

export function App(){
  const [query,setQuery]=useState('')
  const [list,setList]=useState([])
  const [id,setId]=useState(Number(location.hash.slice(1))||null)
  const [run,setRun]=useState(null)
  const [open,setOpen]=useState(innerWidth>760)
  const [busy,setBusy]=useState(false)
  const [offline,setOffline]=useState(null)
  const [error,setError]=useState('')
  const [limit,setLimit]=useState(20)
  const input=useRef()
  const [search,setSearch]=useState('')
  const matches=list.filter(row=>row.query.toLowerCase().includes(search.toLowerCase()))
  useEffect(()=>{
    const change=()=>{setId(Number(location.hash.slice(1))||null);setRun(null);setError('');window.scrollTo(0,0)}
    window.addEventListener('hashchange',change)
    return ()=>window.removeEventListener('hashchange',change)
  },[])
  useEffect(()=>{
    let stopped=false,timer
    async function poll(){
      let delay=10000, historyLoaded=false
      try{
        const rows=await request('/runs?limit='+limit)
        if(stopped)return
        historyLoaded=true;setOffline(false);setList(rows)
        if(rows.some(r=>r.status==='running'))delay=1200
        if(id){
          const current=await request('/runs/'+id)
          if(stopped)return
          setRun(current);setError('')
          if(current.status==='running')delay=1200
        }
      }catch(err){
        if(stopped)return
        if(id && err.status===404 && historyLoaded){
          setRun(null);setError('Run not found. Select another run or start a new task.')
          timer=setTimeout(poll,delay);return
        }
        setOffline(true);delay=3000
      }
      timer=setTimeout(poll,delay)
    }
    poll()
    return ()=>{stopped=true;clearTimeout(timer)}
  },[id,limit])
  function select(key='',text=''){
    location.hash=String(key)
    setQuery(text);setError('')
    if(innerWidth<=760)setOpen(false)
    if(!key) setTimeout(()=>input.current?.focus(),60)
  }
  async function submit(e){
    e.preventDefault()
    if(!query.trim()||busy)return
    setBusy(true);setError('')
    try{
      const row=await request('/run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({query})})
      select(row.id)
    }catch{setError('Could not submit the task. Check the API and try again.')}
    finally{setBusy(false)}
  }
  return <div className={open?'layout open':'layout'}>
    {open && <><button aria-label="Close history" className="shade" onClick={()=>setOpen(false)}/>
    <aside>
      <button type="button" className="brand" aria-label="ODIN home" onClick={()=>select()}><Mark/>ODIN</button>
      <button className="new" onClick={()=>select()}><Plus/>New task</button>
      <label><Search/><input type="search" placeholder="Search history" aria-label="Search loaded history" value={search} onChange={e=>setSearch(e.target.value)}/></label>
      <div className="label"><History/> Run history</div>
      <nav>{!list.length && <p>{offline?'History unavailable':'Your tasks will appear here.'}</p>}
      {!matches.length && !!list.length && <p>No matching runs</p>}
      {matches.map(row=><button className={id===row.id?'selected':''} key={row.id} onClick={()=>select(row.id)}>
        <span>{row.query}</span><small><i className={row.status}/>{row.status} · {date(row.created_at)}</small>
      </button>)}
      {list.length===limit && limit<100 && <button onClick={()=>setLimit(limit+20)}>Show more</button>}</nav>
      <footer><Database/> SQLite · Local history</footer>
    </aside></>}
    <main>
      <header><button aria-label="Toggle history" onClick={()=>setOpen(!open)}><PanelLeft/></button>Workspace
        <small><i className={offline?'failed':offline===null?'running':''}/>{offline?'API unavailable':offline===null?'Connecting':'API connected'}</small>
      </header>
      {offline && <p className="error">Cannot reach ODIN. Check that FastAPI is running on port 8000. Retrying…</p>}
      {id ? <div className="result">{error && <p className="error">{error}</p>}
        {run?<Results key={run.id} run={run} reuse={text=>select('',text)}/>:!offline && !error && 'Loading run…'}</div> :
      <div className="home">
        <Waves/><div className="emblem"><Mark/></div>
        <h1>What should we <span>work on?</span></h1>
        <p>ODIN plans your task, assigns specialist agents and reviews the result.</p>
        <form onSubmit={submit}>
          <textarea aria-label="Task" maxLength={4000} ref={input} value={query} onChange={e=>setQuery(e.target.value)}
            placeholder="Describe a task for the agents…" onKeyDown={e=>{if(e.key==='Enter'&&(e.ctrlKey||e.metaKey))submit(e)}}/>
          <div className="row"><Network/> Sequential workflow <kbd>Ctrl + Enter</kbd>
          <button disabled={!query.trim()||busy}>{busy?'Starting…':'Run task'} <ArrowUp/></button></div>
        </form>
        {error && <p className="error">{error}</p>}
        <div className="examples">{examples.map(([Icon,title,text])=>
          <button key={title} onClick={()=>select('',text)}><div className="row"><Icon/>{title}<ArrowUpRight/></div>{text}</button>)}</div>
      </div>}
    </main>
  </div>
}
if (typeof document !== 'undefined') createRoot(document.getElementById('root')).render(<App/>)
