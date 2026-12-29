// Cópia estática da Gold. A página pública não depende do servidor Python.
let snapshot
async function abrirBase(){
  const r=await fetch('./dados.bin?v='+document.documentElement.dataset.versao,{cache:'no-cache'})
  if(!r.ok)throw Error('Não foi possível carregar a base publicada.')
  const bytes=new Uint8Array(await r.arrayBuffer())
  const stream=new Blob([bytes]).stream()
  return new Response(bytes[0]===31?stream.pipeThrough(new DecompressionStream('gzip')):stream).json()
}
function somar(grupo,chave,linha){
  if(!grupo.has(chave))grupo.set(chave,Array(8).fill(null))
  const totais=grupo.get(chave)
  for(let i=0;i<8;i++){
    const v=linha[i+3]
    if(v!=null)totais[i]+=v
  }
}
function metricas(t=[]){
  const [viagens,seg,metros,comDist,comTotal,taxi,app,gorjeta]=t
  const dolar=v=>v==null?null:v/100
  return {viagens:viagens??null,minutos:viagens?seg/viagens/60:null,km:comDist?metros/comDist/1000:null,
          ticket:comTotal?taxi/comTotal/100:null,taxis:dolar(taxi),apps:dolar(app),
          gorjetas:dolar(gorjeta),comDist,comTotal}
}
async function consultarPublico(q){
  if(!snapshot)snapshot=abrirBase().catch(e=>{snapshot=null;throw e})
  const base=await snapshot
  const {meses,utc}=base
  const distritos=[...new Set(Object.values(base.zonas).map(v=>v[0]))].sort()
  const inicio=q.get('inicio')||meses.at(-12)||meses[0],fim=q.get('fim')||meses.at(-1)
  const antes=prev(inicio),ate=prev(fim)
  const servico=q.get('tipo'),local=q.get('distrito')
  const totais=new Map(),mensal=new Map(),categorias=new Map(),origens=new Map(),semana=Array(7).fill(0)
  for(const r of base.linhas){
    const [m,t,z]=r
    if(m<antes||m>fim||(servico&&t!==servico)||(local&&base.zonas[z][0]!==local))continue
    somar(mensal,m,r)
    if(m<=ate)somar(totais,'antes',r)
    if(m<inicio)continue
    somar(totais,'atual',r)
    somar(categorias,t,r)
    somar(origens,z,r)
    for(let i=0;i<7;i++)semana[i]+=r[11+i]||0
  }
  const ordenar=(a,b)=>b.viagens-a.viagens||(a.idZona||0)-(b.idZona||0)
  const serie=[...mensal].map(([mes,v])=>({mes,...metricas(v)}))
  const zonas=[...origens].map(([idZona,v])=>({idZona,distrito:base.zonas[idZona][0],zona:base.zonas[idZona][1],...metricas(v)})).sort(ordenar)
  const servicos=[...categorias].map(([tipo,v])=>({tipo,...metricas(v)})).sort(ordenar)
  const dias=semana.map((viagens,i)=>({dia:i+1,viagens})).filter(d=>d.viagens)
  const comparar=meses.filter(m=>m>=inicio&&m<=fim).every(m=>mensal.has(m)&&mensal.has(prev(m)))
  return {meses,utc,distritos,inicio,fim,serie,zonas,servicos,dias,parcial:false,
          atual:metricas(totais.get('atual')),anterior:comparar?metricas(totais.get('antes')):{}}
}
document.getElementById('refresh').addEventListener('click',()=>{snapshot=null})
