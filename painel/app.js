const $ = id => document.getElementById(id)
const icons={
 grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
 pin:'M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 1 1 16 0M15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
 refresh:'M20 11a8 8 0 1 0-2 7M20 5v6h-6',reset:'M4 11a8 8 0 1 1 2 7M4 5v6h6',
 arrow:'M3 12h17m-7-7 7 7-7 7',download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
 calendar:'M3 5h18v16H3zM3 10h18M8 3v4m8-4v4',car:'M3 11l3-6h12l3 6v7H3zM3 11h18M6 15h2m8 0h2M5 18v2m14-2v2',
 time:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 6v6l4 2',
 route:'M7 5h10a3.5 3.5 0 0 1 0 7H7a3.5 3.5 0 0 0 0 7h10M7 5a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0M22 19a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0',
 cash:'M2 5h20v14H2zM15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0M5 12h1m12 0h1'
}
const icon=k=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+icons[k]+'"/></svg>'
document.querySelectorAll('[data-i]').forEach(i=>i.innerHTML=icon(i.dataset.i))
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const meses='Jan Fev Mar Abr Mai Jun Jul Ago Set Out Nov Dez'.split(' ')
const label=m=>meses[+m.slice(5)-1]+' '+m.slice(0,4)
const prev=m=>(+m.slice(0,4)-1)+m.slice(4)
const num=(v,d=0)=>v==null?'—':v.toLocaleString('pt-BR',{minimumFractionDigits:d,maximumFractionDigits:d})
const compact=(n,d=1)=>n>=1e6?num(n/1e6,d)+' mi':n>=1e3?num(n/1e3,d)+' mil':num(n)
const usd=n=>n==null?'—':'US$ '+num(n,2)
const fmt=(k,v)=>v==null?'—':k==='viagens'?num(v):k==='ticket'?usd(v):num(v,2)+(k==='km'?' km':' min')
const serv={fhvhv:['FHVHV','#3268e8','Aplicativos de alto volume'],yellow:['Yellow Taxi','#ffbe32','Táxi amarelo'],fhv:['FHV','#26b49b','Veículos contratados'],green:['Green Taxi','#9265dd','Táxi verde']}
const campos=[['viagens','Total de viagens','car','#2862e9','#e8f0ff'],['minutos','Duração média','time','#079a82','#e2f8f2'],['km','Distância média','route','#8450db','#f1eaff'],['ticket','Ticket médio · táxis','cash','#d98a05','#fff3d5']]
const distritos={'N/A':'Fora de NYC','Unknown':'Desconhecido','EWR':'Newark (EWR)'}
const distrito=d=>distritos[d]||d
let automatico=true, dados, sequencia=0, detalhe=false, ordem='viagens', sentido=-1
const selecionados=()=>dados.serie.filter(r=>r.mes>=dados.inicio&&r.mes<=dados.fim)
function spark(k,color){
 const vs=selecionados().map(v=>v[k]).filter(x=>x!=null)
 if(vs.length<2)return ''
 const min=Math.min(...vs),max=Math.max(...vs)
 const p=vs.map((v,i)=>[2+i*96/(vs.length-1),34-28*(v-min)/(max-min||1)])
 const line=p.map(([x,y],i)=>(i?'L':'M')+x+','+y).join(' ')
 return `<svg class="spark" viewBox="0 0 100 44" aria-hidden="true"><defs><linearGradient id="g${k}" x2="0" y2="1"><stop stop-color="${color}" stop-opacity=".24"/><stop offset="1" stop-color="${color}" stop-opacity="0"/></linearGradient></defs><path d="${line} V44 H2Z" fill="url(#g${k})"/><path d="${line}" stroke-width="2.2" stroke="${color}" fill="none" stroke-linejoin="round"/></svg>`
}
function cards(){
 $('cards').innerHTML=campos.map(([k,t,ic,c,b])=>{
  const v=dados.atual[k],p=dados.anterior[k],delta=v!=null&&p&&!dados.parcial?(v/p-1)*100:null
  const val=v==null?'—':k==='viagens'?compact(v):k==='ticket'?'<small>US$</small>'+num(v,2):num(v,2)+' <small>'+(k==='km'?'km':'min')+'</small>'
  const change=delta==null?(v==null?'Sem dados para o filtro':'Sem comparação anual'):`<b class="${delta<0?'down':''}">${delta<0?'↘':'↗'} ${num(Math.abs(delta),1)}%</b> vs. ano anterior`
  return `<article style="--accent:${c};--faint:${b}" title="${t}: ${fmt(k,v)}"><div class="mini"><i>${icon(ic)}</i>${t}</div><div class="stat">${val}</div><div class="change">${change}</div>${spark(k,c)}</article>`
 }).join('')
}
function tooltip(e,html){
 const el=$('tip');el.innerHTML=html;el.hidden=false
 el.style.left=Math.max(5,Math.min(innerWidth-el.offsetWidth-8,e.clientX+14))+'px'
 el.style.top=Math.max(5,Math.min(innerHeight-el.offsetHeight-8,e.clientY+10))+'px'
}
function chart(){
 if(!dados||detalhe||$('result').hidden)return
 const k=$('metrica').value, box=$('line'),w=box.clientWidth,h=box.clientHeight
 if(!w)return
 const rows=Object.fromEntries(dados.serie.map(r=>[r.mes,r]))
 const keys=dados.meses.filter(m=>m>=dados.inicio&&m<=dados.fim)
 const a=keys.map(m=>rows[m]?.[k]),b=keys.map(m=>rows[prev(m)]?.[k])
 const before=b.some(v=>v!=null)
 const period=ms=>ms[0]===ms.at(-1)?label(ms[0]):label(ms[0])+' – '+label(ms.at(-1))
 $('legend').innerHTML='<span><b></b>'+period(keys)+'</span>'+(before?'<span><b class="prev"></b>'+period(keys.map(prev))+'</span>':'')
 if(!a.some(v=>v!=null)){box.innerHTML='<p class="empty">Sem dados para esta métrica.</p>';return}
 const vals=[...a,...b].filter(v=>v!=null), top=16, bottom=h-28,left=48,right=w-16
 const raw=(Math.max(...vals)-Math.min(...vals))||Math.abs(vals[0])*.2||1
 const power=10**Math.floor(Math.log10(raw/4))
 const step=[1,1.5,2,2.5,3,4,5,6,8,10].map(x=>x*power).find(x=>x>=raw/4)||power*10
 const lo=Math.floor(Math.min(...vals)/step)*step,hi=Math.ceil(Math.max(...vals)/step)*step+(Math.max(...vals)===lo?step:0)
 const X=i=>keys.length===1?(left+right)/2:left+(right-left)*i/(keys.length-1)
 const Y=v=>bottom-(bottom-top)*(v-lo)/(hi-lo)
 let svg=`<defs><linearGradient id="area" x2="0" y2="1"><stop stop-color="#3977ff" stop-opacity=".22"/><stop offset="1" stop-color="#3977ff" stop-opacity=".01"/></linearGradient></defs>`
 for(let v=lo;v<=hi+step/100;v+=step){
  const y=Y(v), val=k==='viagens'?compact(v,step>=1e6&&step%1e6===0?0:1):num(v,step>=1&&Number.isInteger(step)?0:step<.1?2:1)
  svg+=`<path d="M${left} ${y}H${right}" stroke="#dfe6f1" stroke-dasharray="3 4"/><text x="${left-8}" y="${y+4}" text-anchor="end">${val}</text>`
 }
 for(const [series,prior] of [[b,true],[a,false]]){
  let path=''
  series.forEach((v,i)=>{
   if(v==null)return
   const x=X(i),y=Y(v),last=series[i-1],mid=(X(i-1)+x)/2
   if(last==null)path='M'+x+' '+y
   else path+=` C${mid} ${Y(last)},${mid} ${y},${x} ${y}`
   if(series[i+1]==null){
    let j=i;while(j>0&&series[j-1]!=null)j--
    if(!prior)svg+=`<path d="${path} L${x} ${bottom} H${X(j)} Z" fill="url(#area)"/>`
    svg+=`<path d="${path}" fill="none" stroke="${prior?'#99aaca':'#2863eb'}" stroke-width="${prior?2:3}" ${prior?'stroke-dasharray="5 5"':''}/>`
   }
  })
  series.forEach((v,i)=>{if(v!=null&&(!prior||series.length===1))svg+=`<circle cx="${X(i)}" cy="${Y(v)}" r="3.7" fill="white" stroke="${prior?'#99aaca':'#2863eb'}" stroke-width="2.3"/>`})
 }
 const band=keys.length===1?right-left:(right-left)/(keys.length-1)
 keys.forEach((m,i)=>{
  if(i%Math.ceil(keys.length/(w<480?6:12))===0)svg+=`<text text-anchor="middle" x="${X(i)}" y="${h-5}">${label(m).slice(0,3)+(keys.length>12?'/'+m.slice(2,4):'')}</text>`
  svg+=`<rect data-index="${i}" x="${Math.max(left-4,X(i)-band/2)}" y="0" width="${keys.length>1&&!i?band/2+4:Math.min(band,w-X(i)+band/2)}" height="${bottom}" fill="transparent"/>`
 })
 box.innerHTML=`<svg width="100%" height="100%" role="img" aria-label="Evolução da métrica por mês">${svg}</svg>`
 box.querySelectorAll('rect').forEach(el=>el.onpointermove=e=>{
  const i=+el.dataset.index
  tooltip(e,'<b>'+label(keys[i])+'</b> · '+fmt(k,a[i])+(before?'<br>'+label(prev(keys[i]))+' · '+fmt(k,b[i]):''))
 })
 box.onpointerleave=()=>{$('tip').hidden=true}
}
function breakdown(){
 const total=dados.atual.viagens, zonas=dados.zonas.filter(z=>![264,265,-1].includes(z.idZona)), empty='<p class="empty">Sem dados neste recorte.</p>'
 let offset=0,arcs='',parts=''
 for(const s of dados.servicos){
  const [nome,cor,descricao]=serv[s.tipo],pc=s.viagens/total*100
  const arco=dados.servicos.length===1?pc:pc-Math.min(.48,pc*.2)
  arcs+=`<circle cx="100" cy="100" r="82" pathLength="100" stroke-width="28" fill="none" stroke="${cor}" stroke-dasharray="${arco} ${100-arco}" stroke-dashoffset="${-offset}"><title>${nome} · ${num(s.viagens)}</title></circle>`
  offset+=pc
  parts+=`<button class="row" data-service="${s.tipo}" title="${descricao} · ${num(s.viagens)} viagens"><span><span class="dot" style="background:${cor}"></span>${nome}<small>${compact(s.viagens)}</small></span><b>${num(pc,1)}%</b></button>`
 }
 $('donut').innerHTML=total?`<div class="ring"><svg viewBox="0 0 200 200">${arcs}</svg><div class="center"><strong>${compact(total)}</strong>viagens</div></div><div class="parts">${parts}</div>`:empty
 document.querySelectorAll('[data-service]').forEach(btn=>btn.onclick=()=>{$('tipo').value=$('tipo').value===btn.dataset.service?'':btn.dataset.service;load()})
 $('rank').innerHTML=zonas.slice(0,5).map(z=>`<div class="rankRow" title="${esc(z.zona)} · ${esc(z.distrito)} · ${num(z.viagens)}"><span>${esc(z.zona)}</span><div class="track"><div style="width:${z.viagens/zonas[0].viagens*100}%"></div></div><b>${compact(z.viagens)}</b></div>`).join('')||empty
 const dif=total-zonas.reduce((n,z)=>n+z.viagens,0)
 if(dif>0)$('rank').innerHTML+='<p class="note">'+num(dif)+' viagens sem zona identificada em NYC ficam fora deste ranking.</p>'
 const max=Math.max(...dados.dias.map(r=>r.viagens))
 $('week').innerHTML=dados.dias.map(r=>`<div class="day ${r.viagens===max?'top':''}" title="${num(r.viagens)} viagens"><b>${compact(r.viagens)}</b><div style="height:${r.viagens/max*122}px"></div>${'Seg Ter Qua Qui Sex Sáb Dom'.split(' ')[r.dia-1]}</div>`).join('')||empty
 $('money').innerHTML=[['Total dos táxis','taxis'],['Tarifa-base de FHVHV','apps'],['Gorjetas informadas','gorjetas']].map(([t,k])=>'<div>'+t+'<b>'+usd(dados.atual[k])+'</b></div>').join('')
}
const colunas={zona:'Zona',distrito:'Distrito',viagens:'Viagens',minutos:'Duração média',km:'Distância média',ticket:'Ticket médio · táxis'}
function lista(){
 const q=$('search').value.toLowerCase().trim()
 return dados.zonas.filter(z=>(z.zona+' '+distrito(z.distrito)).toLowerCase().includes(q)).sort((a,b)=>{
  const x=a[ordem],y=b[ordem]
  if(x==null||y==null)return (x==null)-(y==null)
  return sentido*(typeof x==='string'?x.localeCompare(y):x-y)
 })
}
function table(){
 if(!dados)return
 const linhas=lista()
 $('totalZones').textContent=num(linhas.length)+' zonas de embarque'
 $('cols').innerHTML=Object.entries(colunas).map(([k,t])=>`<th><button data-col="${k}">${t}${ordem===k?(sentido===1?' ↑':' ↓'):''}</button></th>`).join('')
 document.querySelectorAll('[data-col]').forEach(btn=>btn.onclick=()=>{
  const k=btn.dataset.col;sentido=ordem===k?-sentido:['zona','distrito'].includes(k)?1:-1;ordem=k;table()
 })
 $('rows').innerHTML=linhas.map(z=>'<tr>'+Object.keys(colunas).map(k=>'<td>'+esc(k==='zona'?z.zona:k==='distrito'?distrito(z.distrito):fmt(k,z[k]))+'</td>').join('')+'</tr>').join('')
}
function aba(z){
 detalhe=z;$('detail').hidden=!z;$('overview').hidden=z
 $('visao').classList.toggle('on',!z);$('zonas').classList.toggle('on',z)
 document.querySelector('h1').textContent=z?'Zonas de embarque':'Visão geral'
 $('subtitle').textContent=z?'Compare a demanda e as médias por zona de origem':'Viagens de táxi e transporte por aplicativo em Nova York'
 if(!z)$('search').value=''
 if(z)table();else chart()
}
$('visao').onclick=()=>aba(false)
$('zonas').onclick=$('all').onclick=()=>{aba(true);window.scrollTo(0,0)}
$('search').oninput=table
$('metrica').onchange=chart
$('export').onclick=()=>{
 const keys=['idZona',...Object.keys(colunas),'taxis','apps','gorjetas','comDist','comTotal']
 const csv=v=>'"'+String(v??'').replaceAll('"','""')+'"'
 const dec=v=>typeof v==='number'?String(Number(v.toFixed(4))).replace('.',','):v
 const linhas=[['inicio','fim','servico',...keys],...lista().map(z=>[dados.inicio,dados.fim,$('tipo').value||'Todos',...keys.map(k=>dec(z[k]))])]
 const url=URL.createObjectURL(new Blob(['\ufeff'+linhas.map(l=>l.map(csv).join(';')).join('\r\n')],{type:'text/csv;charset=utf-8'}))
 const a=document.createElement('a');a.href=url;a.download='NYC-'+dados.inicio+'-'+dados.fim+'-zonas.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),3000)
}
function options(id,arr,fn,val){
 $(id).replaceChildren(...arr.map(v=>new Option(fn(v),v)));$(id).value=val
}
async function load(){
 const n=++sequencia, q=new URLSearchParams()
 for(const k of ['inicio','fim','tipo','distrito'])if($(k).value&&(!automatico||!['inicio','fim'].includes(k)))q.set(k,$(k).value)
 $('export').disabled=true;$('status').hidden=false;$('status').textContent='Atualizando indicadores…'
 try{
  const data=typeof consultarPublico==='function'?await consultarPublico(q):await (await fetch('/dados?'+q)).json()
  if(n!==sequencia)return
  if(data.erro)throw Error(data.erro)
  dados=data
  for(const k of ['inicio','fim'])options(k,data.meses,label,data[k])
  options('distrito',['',...data.distritos],d=>d?distrito(d):'Todos os distritos',q.get('distrito')||'')
  $('data').textContent='Atualizado em '+new Date(data.utc).toLocaleDateString('pt-BR')
  $('range').textContent='Base disponível de '+label(data.meses[0])+' a '+label(data.meses.at(-1))
  $('result').hidden=false;$('export').disabled=!data.atual.viagens
  $('status').hidden=!!data.atual.viagens&&!data.parcial
  $('status').textContent=!data.atual.viagens?'Nenhuma viagem encontrada. Tente outro filtro.':'Período com cobertura parcial. Há meses ou serviços ainda não publicados.'
  cards();breakdown();aba(detalhe)
 }catch(e){
  if(n!==sequencia)return
  $('result').hidden=true;$('status').hidden=false;$('status').textContent=e.message
 }
}
for(const k of ['inicio','fim','tipo','distrito'])$(k).onchange=()=>{
 if(k==='inicio'||k==='fim')automatico=false
 if($('inicio').value>$('fim').value)$(k==='inicio'?'fim':'inicio').value=$(k).value
 load()
}
$('refresh').onclick=()=>load()
$('reset').onclick=()=>{
 automatico=true
 for(const k of ['inicio','fim','tipo','distrito','search'])$(k).value=''
 $('metrica').value='viagens';load()
}
new ResizeObserver(chart).observe($('line'))
load()
