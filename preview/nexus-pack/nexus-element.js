/* Optional Web Component: <nexus-orb state="listening"></nexus-orb> */
class NexusOrbElement extends HTMLElement {
  static get observedAttributes(){return ['state','intensity','speed','paused'];}
  constructor(){
    super();this.attachShadow({mode:'open'});this.shadowRoot.innerHTML=`<style>:host{display:block;width:100%;height:100%;min-height:200px;position:relative}canvas{width:100%;height:100%;display:block}svg{position:absolute;left:50%;top:43%;width:24%;transform:translate(-50%,-50%);fill:none;stroke:#54f1f8;opacity:0;transition:opacity .5s;filter:drop-shadow(0 0 8px #1bd8ff);pointer-events:none}:host([state="complete"]) svg{opacity:1}circle{stroke-width:.6;stroke-dasharray:2 2;opacity:.55}path{stroke-width:3;stroke-linecap:round;stroke-linejoin:round}@media(prefers-reduced-motion:reduce){svg{transition:none}}</style><canvas role="img" aria-label="Estado visual da inteligência artificial"></canvas><svg viewBox="0 0 120 120" aria-hidden="true"><circle cx="60" cy="60" r="43"/><path d="m39 60 15 15 29-32"/></svg>`;
    this.previous=0;this.frame=0;this.reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
  }
  connectedCallback(){
    if(!window.NexusOrb)throw new Error('Carregue orb.js antes de nexus-element.js.');
    this.orb=new NexusOrb(this.shadowRoot.querySelector('canvas'),{quality:'high'});this.sync();
    const animate=now=>{if(!this.isConnected)return;const dt=this.previous?Math.min((now-this.previous)/1000,.06):0;this.previous=now;if(!document.hidden)this.orb.render(dt,this.hasAttribute('paused')||this.reduced);this.frame=requestAnimationFrame(animate);};this.frame=requestAnimationFrame(animate);
  }
  disconnectedCallback(){cancelAnimationFrame(this.frame);this.orb?.destroy();this.orb=null;this.previous=0;}
  attributeChangedCallback(){this.sync();}
  sync(){if(!this.orb)return;const state=this.getAttribute('state')||'idle';if(NexusOrb.states.includes(state))this.orb.setState(state);const intensity=Number(this.getAttribute('intensity')??.7),speed=Number(this.getAttribute('speed')??1);this.orb.intensity=Math.max(0,Math.min(1,Number.isFinite(intensity)?intensity:.7));this.orb.speed=Math.max(.2,Math.min(2,Number.isFinite(speed)?speed:1));}
  set state(value){this.setAttribute('state',value);}get state(){return this.getAttribute('state')||'idle';}
  set audioLevel(value){this.orb?.setEnergy(value);}
}
if(!customElements.get('nexus-orb'))customElements.define('nexus-orb',NexusOrbElement);
