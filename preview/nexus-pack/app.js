'use strict';
const states=[
  {name:'Em repouso',short:'Repouso',description:'Forma estável e suave, flutuando à espera do próximo pensamento.',card:'Forma estável e suave, flutuando em miniatura.',status:'Pronta para o próximo pensamento',color:'#24a8ff'},
  {name:'Ouvindo você',short:'Ouvindo',description:'A esfera se expande e pulsa conforme você fala, acompanhando a intensidade da sua voz.',card:'A esfera se expande e pulsa conforme você fala.',status:'Cada palavra ganha movimento',color:'#21bbff'},
  {name:'Processando',short:'Processando',description:'Órbitas se cruzam em movimentos mais rápidos enquanto a inteligência organiza a sua solicitação.',card:'Órbitas em movimento enquanto analisa sua solicitação.',status:'Conectando ideias e possibilidades',color:'#1caaff'},
  {name:'Falando',short:'Falando',description:'Um núcleo de luz pulsa com a voz. Ondas e anéis se expandem no ritmo de cada palavra.',card:'Luz e ondas em sincronia com cada palavra.',status:'Transformando pensamento em voz',color:'#6ec9ff'},
  {name:'Modo silencioso',short:'Silencioso',description:'Uma presença discreta. Menos luz, movimento reduzido e uma esfera menor.',card:'Presença discreta',status:'Presente, em silêncio',color:'#368ed3'},
  {name:'Aviso / atenção',short:'Atenção',description:'Partículas douradas e pontos de luz indicam que algo precisa da sua atenção.',card:'Algo precisa de você',status:'Um detalhe precisa de atenção',color:'#eeb772'},
  {name:'Erro',short:'Erro',description:'A esfera assume um tom vermelho, com pulsos irregulares e pequenas instabilidades na superfície.',card:'Uma pausa para corrigir',status:'Não foi possível concluir a ação',color:'#fb4e36'},
  {name:'Executando tarefa',short:'Executando',description:'Órbitas violeta mantêm um movimento contínuo enquanto uma tarefa está em andamento.',card:'A inteligência em ação',status:'Trabalhando na sua solicitação',color:'#9a79ff'},
  {name:'Concluído',short:'Concluído',description:'A esfera se estabiliza em ciano. Um sinal no centro confirma que tudo foi concluído.',card:'Tudo pronto',status:'Tarefa concluída com sucesso',color:'#41dfe6'}
];
const $=id=>document.getElementById(id);
const completeSvg='<svg class="completion" viewBox="0 0 120 120" aria-hidden="true"><circle cx="60" cy="60" r="43"/><path d="m39 60 15 15 29-32"/></svg>';
const orbs=[];let selected=0,view='gallery',paused=matchMedia('(prefers-reduced-motion: reduce)').matches;
let focusOrb=null,frame=0,last=performance.now(),stream=null,audioContext=null,analyser=null,audioSource=null,audioBuffer=null,micPending=false,demoTimer=null,toastTimer=null;
states.forEach((s,i)=>{
  const card=document.createElement('button');card.className='state-card';card.setAttribute('aria-label','Explorar: '+s.name);
  const rgb=NexusOrb.palettes[i].map(x=>Math.round(x*255)).join(',');
  card.innerHTML=`<div class="orb-host ${i===8?'is-complete':''}" style="--rgb:${rgb}"><canvas aria-hidden="true"></canvas>${i===8?completeSvg:''}</div><div class="card-text"><h2>${i<4?`<span class="state-number">${i+1}.</span>`:''}${s.name}</h2><p>${s.card}</p></div>`;
  $(i<4?'primary-grid':'secondary-grid').append(card);
  const orb=new NexusOrb(card.querySelector('canvas'),{state:i});orbs.push(orb);
  card.addEventListener('click',()=>{setState(i);setView('focus');});
  const btn=document.createElement('button');btn.style.setProperty('--state-color',s.color);btn.innerHTML=`<i></i><span>${s.short}</span>`;btn.setAttribute('aria-pressed',i===0?'true':'false');btn.title=s.name;btn.addEventListener('click',()=>{stopDemo();setState(i);});$('state-buttons').append(btn);
});
const intersection=new IntersectionObserver(entries=>{for(const entry of entries){const orb=orbs.find(o=>o.canvas===entry.target);if(orb)orb.inViewport=entry.isIntersecting;}},{rootMargin:'50px'});orbs.forEach(o=>{o.inViewport=true;intersection.observe(o.canvas);});
function setState(i){
  if(typeof i==='string')i=NexusOrb.states.indexOf(i);if(!Number.isInteger(i)||i<0||i>=states.length)throw new RangeError('Estado inválido');
  selected=i;const s=states[i];focusOrb?.setState(i);
  $('state-title').textContent=s.name;$('state-description').textContent=s.description;$('stage-tag').textContent=String(i+1).padStart(2,'0')+' / '+s.name.toUpperCase();$('stage-status').textContent=s.status;
  $('focus').style.setProperty('--accent',s.color);$('focus-canvas').parentElement.classList.toggle('is-complete',i===8);
  [...$('state-buttons').children].forEach((b,n)=>{b.classList.toggle('active',n===i);b.setAttribute('aria-pressed',String(n===i));});
  window.dispatchEvent(new CustomEvent('nexus:statechange',{detail:{state:NexusOrb.states[i],index:i}}));
}
function setView(next){
  view=next;const isGallery=next==='gallery';$('gallery').classList.toggle('hidden',!isGallery);$('focus').classList.toggle('hidden',isGallery);
  $('gallery-tab').classList.toggle('active',isGallery);$('focus-tab').classList.toggle('active',!isGallery);$('gallery-tab').setAttribute('aria-pressed',String(isGallery));$('focus-tab').setAttribute('aria-pressed',String(!isGallery));
  if(!isGallery){if(!focusOrb)focusOrb=new NexusOrb($('focus-canvas'),{state:selected,quality:'high',intensity:Number($('intensity').value)/100});focusOrb.resize();focusOrb.speed=Number($('speed').value)/100;}
  else {stopDemo();stopMic();orbs.forEach(o=>o.resize());}
}
$('gallery-tab').addEventListener('click',()=>setView('gallery'));$('focus-tab').addEventListener('click',()=>setView('focus'));document.querySelector('.brand').addEventListener('click',e=>{e.preventDefault();setView('gallery');});
function updatePause(){const text=paused?'Retomar animações':'Pausar animações';$('pause').setAttribute('aria-label',text);$('pause').title=text;$('pause').innerHTML=paused?'<svg viewBox="0 0 20 20"><path d="m7 4 8 6-8 6Z"/></svg>':'<svg viewBox="0 0 20 20"><path d="M7 5v10M13 5v10"/></svg>';document.querySelector('.live-indicator').innerHTML=paused?'<i style="background:#bfa475"></i> ANIMAÇÕES PAUSADAS':'<i></i> SISTEMA VISUAL ATIVO';}
$('pause').addEventListener('click',()=>{paused=!paused;updatePause();if(paused)stopDemo();});updatePause();
$('intensity').addEventListener('input',()=>{const v=Number($('intensity').value);$('intensity-value').value=v+'%';if(focusOrb)focusOrb.intensity=v/100;});
$('speed').addEventListener('input',()=>{const v=Number($('speed').value)/100;$('speed-value').value=v.toFixed(1)+'×';if(focusOrb)focusOrb.speed=v;});
function toast(text){$('toast').textContent=text;$('toast').classList.add('show');clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').classList.remove('show'),3500);}
function stopMic(){
  stream?.getTracks().forEach(t=>t.stop());stream=null;audioSource?.disconnect();audioSource=null;analyser=null;audioBuffer=null;
  if(audioContext){audioContext.close().catch(()=>{});audioContext=null;}
  focusOrb?.setEnergy(null);$('mic').classList.remove('recording');$('mic').querySelector('span').textContent='Testar com microfone';$('mic-note').textContent='O áudio é analisado apenas neste dispositivo.';$('energy-label').textContent='SINAL SIMULADO';
}
$('mic').addEventListener('click',async()=>{
  if(stream){stopMic();return;}if(micPending)return;stopDemo();
  if(!navigator.mediaDevices?.getUserMedia){$('mic-note').textContent='O microfone precisa de HTTPS ou de localhost e de um navegador compatível.';return;}
  micPending=true;$('mic').disabled=true;
  try{
    const acquired=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true},video:false});
    if(view!=='focus'){acquired.getTracks().forEach(t=>t.stop());return;}
    stream=acquired;audioContext=new (window.AudioContext||window.webkitAudioContext)();await audioContext.resume();analyser=audioContext.createAnalyser();analyser.fftSize=1024;analyser.smoothingTimeConstant=.75;audioSource=audioContext.createMediaStreamSource(stream);audioSource.connect(analyser);audioBuffer=new Float32Array(analyser.fftSize);
    setState(1);paused=false;updatePause();$('mic').classList.add('recording');$('mic').querySelector('span').textContent='Desativar microfone';$('mic-note').textContent='Microfone ativo. Fale para mover a esfera.';$('energy-label').textContent='MICROFONE AO VIVO';
    stream.getTracks()[0].addEventListener('ended',stopMic,{once:true});
  }catch(e){stopMic();$('mic-note').textContent=e.name==='NotAllowedError'?'Acesso ao microfone não autorizado. Você pode continuar com o sinal simulado.':'Não foi possível acessar o microfone. Confira se ele está conectado.';}
  finally{micPending=false;$('mic').disabled=false;}
});
let smoothed=0;
function tick(now){
  const dt=Math.min((now-last)/1000,.06);last=now;
  if(!document.hidden){
    if(analyser&&audioBuffer){analyser.getFloatTimeDomainData(audioBuffer);let sum=0;for(const x of audioBuffer)sum+=x*x;const rms=Math.sqrt(sum/audioBuffer.length);const level=Math.min(1,Math.max(0,(rms-.005)*9));smoothed+=(level-smoothed)*(level>smoothed?.4:.12);focusOrb?.setEnergy(smoothed);}
    if(view==='gallery'){for(const orb of orbs){orb.visible=orb.inViewport;orb.render(dt,paused);}}
    else {focusOrb?.render(dt,paused);}
  }
  frame=requestAnimationFrame(tick);
}
frame=requestAnimationFrame(tick);
function stopDemo(){clearInterval(demoTimer);demoTimer=null;$('demo').children[1].textContent='Reproduzir sequência de estados';$('demo').children[0].textContent='▷';}
$('demo').addEventListener('click',()=>{
  if(demoTimer){stopDemo();return;}stopMic();paused=false;updatePause();const sequence=[0,1,2,3,7,8,4,5,6];let step=0;setState(sequence[0]);$('demo').children[1].textContent='Parar sequência de estados';$('demo').children[0].textContent='□';demoTimer=setInterval(()=>{step++;if(step>=sequence.length){stopDemo();setState(0);return;}setState(sequence[step]);},3500);
});
$('fullscreen').addEventListener('click',async()=>{try{if(document.fullscreenElement)await document.exitFullscreen();else await document.querySelector('.focus-stage').requestFullscreen();}catch{toast('O modo tela cheia não está disponível neste navegador.');}});
document.addEventListener('fullscreenchange',()=>{setTimeout(()=>focusOrb?.resize(),30);$('fullscreen').setAttribute('aria-label',document.fullscreenElement?'Sair da tela cheia':'Tela cheia');});
$('reference-button').addEventListener('click',()=>$('about').showModal());$('close-about').addEventListener('click',()=>$('about').close());$('about').addEventListener('click',e=>{if(e.target===$('about')){const r=$('about').getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)$('about').close();}});
document.addEventListener('keydown',e=>{if(['INPUT','TEXTAREA','BUTTON'].includes(document.activeElement.tagName)||$('about').open)return;if(e.key>='1'&&e.key<='9'){stopDemo();setState(Number(e.key)-1);setView('focus');}if(e.key==='Escape'&&view==='focus'&&!document.fullscreenElement)setView('gallery');});
window.addEventListener('pagehide',()=>{stopMic();stopDemo();cancelAnimationFrame(frame);});
window.addEventListener('pageshow',e=>{if(e.persisted){last=performance.now();frame=requestAnimationFrame(tick);}});
setState(0);
// Public integration API. Pass an RMS amplitude normalized to 0..1.
window.nexus={setState:(state)=>{setState(state);setView('focus');},setAudioLevel:(level)=>focusOrb?.setEnergy(level),setIntensity:(n)=>{$('intensity').value=Math.max(0,Math.min(100,n*100));$('intensity').dispatchEvent(new Event('input'));},setSpeed:(n)=>{$('speed').value=Math.max(20,Math.min(200,n*100));$('speed').dispatchEvent(new Event('input'));},pause:()=>{paused=true;updatePause();stopDemo();},resume:()=>{paused=false;updatePause();},getState:()=>NexusOrb.states[selected]};
