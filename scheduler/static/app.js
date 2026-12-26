const el = id => document.getElementById(id)
const labels = {adaptive:'Adaptive',fcfs:'FCFS',sjf:'SJF',edf:'EDF',critical:'Critical path',steal:'Work stealing'}
const seconds = n => n.toFixed(2)+' s'
const percent = n => (100*n).toFixed(1)+'%'
let demo, key, timer
let selection = 0
async function api(path, body) {
  const response = await fetch(path, body ? {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)} : {})
  const data = await response.json()
  if (!response.ok) throw Error(data.error)
  return data
}
function report(error) { el('error').textContent=error.message }
function graph(tasks) {
  const coords=new Map(), rows=[]
  while (coords.size<tasks.length) {
    for (const t of tasks) {
      if (coords.has(t.id) || !t.parents.every(k=>coords.has(k))) continue
      const level=Math.max(0,...t.parents.map(k=>coords.get(k).level+1))
      rows[level]=(rows[level]||0)+1
      coords.set(t.id,{level,x:level*178+8,y:rows[level]*66-48})
    }
  }
  const width=rows.length*178-34
  const links=[], nodes=[]
  for (const t of tasks) {
    const {x,y}=coords.get(t.id)
    for (const id of t.parents) {
      const p=coords.get(id)
      links.push(`<path d="M${p.x+128} ${p.y+19} C${p.x+156} ${p.y+19} ${x-26} ${y+19} ${x} ${y+19}" stroke="#a2b1c6" fill="none" marker-end="url(#arrow)"/>`)
    }
    nodes.push(`<g transform="translate(${x} ${y})"><title>${t.id} · ${t.state}</title><rect width="128" height="38" rx="7" class="${t.state}"/><text x="64" y="24" text-anchor="middle" fill="#183652" font-size="13">${t.id.length>15?t.id.slice(0,13)+'…':t.id}</text></g>`)
  }
  el('graph').innerHTML=`<svg width="100%" style="min-width:${width}px" viewBox="0 0 ${width} ${Math.max(...rows)*66+8}"><defs><marker id="arrow" markerWidth="6" markerHeight="6" refX="6" refY="3" orient="auto"><path d="M0 0L6 3L0 6" fill="#96a7bc"/></marker></defs>${links.join('')}${nodes.join('')}</svg>`
}
function render(run) {
  const {metrics:m,tasks,attempts,workers,state}=run
  const active=state==='active', now=m.makespan||0, scale=Math.max(10,Math.ceil(now/5)*5)
  el('start').disabled=active
  el('subtitle').textContent=run.id?`${labels[run.policy]}  ·  ${state}  ·  ${run.id.slice(0,8)}  ·  ${run.tasks.length} tasks`:'16-task demo · Four-stage pipeline'
  el('clock').textContent=seconds(now)+' elapsed'
  const metrics={'Completed':(m.completed||0)+' / '+tasks.length,'Ready queue':m.queued||0,'Mean wait':seconds(m.queue_latency||0),'CPU reserved':percent(m.utilization||0),'Throughput':(m.throughput||0).toFixed(2)+'/s','Miss rate':m.completed?percent(m.miss_rate):'—'}
  el('metrics').innerHTML=Object.entries(metrics).map(([label,v])=>`<div><small>${label}</small><strong>${v}</strong></div>`).join('')
  el('timeline').innerHTML='<div class="ticks">'+Array.from({length:6},(_,i)=>`<span>${scale*i/5}s</span>`).join('')+'</div>'+workers.map((_,i)=>{
    const bars=attempts.filter(a=>a.worker===i).map(a=>{
      const duration=(a.end??now)-a.start
      return `<div class="bar ${a.state}" title="${a.task} · ${a.state} · ${seconds(duration)}" style="left:${100*a.start/scale}%;width:${100*duration/scale}%">${a.task}</div>`
    })
    return `<div class="lane"><span>W0${i+1}</span><div class="track">${bars.join('')}</div></div>`
  }).join('')
  el('workers').innerHTML=workers.map((w,i)=>{
    const current=attempts.find(a=>a.worker===i && !('end' in a))
    const t=tasks.find(t=>t.id===current?.task)
    return `<div class="worker"><b>W0${i+1}</b><div>${w.offline?'Offline':t?'Busy':'Idle'} · ${t?.cpu||0}/${w.cpu} CPU · ${t?.memory||0}/${w.memory} GiB<meter max="${w.cpu}" value="${t?.cpu||0}"></meter></div><button data-worker="${i}" ${active&&!w.offline?'':'disabled'}>Fail</button></div>`
  }).join('')
  graph(tasks)
  el('tasks').innerHTML=tasks.map(t=>{
    const records=attempts.filter(a=>a.task===t.id)
    const last = records.at(-1)
    const result = last?.result_decimal ?? last?.result ?? '—'
    return `<tr><td>${t.id}</td><td>${t.kind||'delay'}</td><td>${t.priority}</td><td>${seconds(t.deadline)}</td><td>${records.length}</td><td>${result}</td><td>${t.state}</td></tr>`
  }).join('')
}
async function compare(body, version) {
  const rows = await api('/compare', body)
  if (version !== selection) return
  const max=Math.max(...rows.map(r=>r.makespan))
  el('compare').innerHTML=rows.map(r=>`<tr><td style="--width:${100*r.makespan/max}%">${labels[r.policy]}</td><td>${r.makespan.toFixed(2)}</td><td>${r.completed?percent(r.miss_rate):'—'}</td></tr>`).join('')
}
async function load(id) {
  clearTimeout(timer)
  const version = ++selection
  el('compare').innerHTML = ''
  el('error').textContent = ''

  function showError(error) {
    if (version === selection) report(error)
  }

  async function refresh() {
    const run = await api('/runs/' + id)
    if (version !== selection) return
    key = id
    render(run)
    if (run.state === 'active') timer = setTimeout(() => refresh().catch(showError), 250)
  }

  await Promise.all([refresh(), compare({run_id: id}, version)]).catch(showError)
}
async function recent() {
  const runs=await api('/runs')
  el('history').innerHTML=runs.map(r=>`<option value="${r.id}">${labels[r.policy]} · ${r.id.slice(0,8)}</option>`).join('')
  if (runs.length) await load(runs[0].id)
  else {
    render({tasks:demo.tasks.map(t=>({...t,state:'waiting'})),metrics:{},workers:demo.workers,attempts:[]})
    await compare({tasks: demo.tasks}, selection).catch(error => {
      if (selection === 0) report(error)
    })
  }
}
el('history').onchange=e=>load(e.target.value).catch(report)
el('workers').onclick=e=>{
  if (e.target.dataset.worker) api('/runs/'+key+'/workers/'+e.target.dataset.worker+'/fail',{}).catch(report)
}
el('start').onclick=async()=>{
  el('error').textContent=''
  try {
    await api('/runs',{tasks:demo.tasks,policy:el('policy').value})
    await recent()
  } catch(e) {report(e)}
}
api('/demo').then(data=>{
  demo=data
  el('policy').innerHTML=Object.entries(labels).map(([id,name])=>`<option value="${id}">${name}</option>`).join('')
  return recent()
}).catch(report)
