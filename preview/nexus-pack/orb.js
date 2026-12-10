/* Nexus Orb v3 — persistent particles with continuous, interruptible morphing. */
(function () {
  'use strict';
  const vertex = `
  precision highp float;
  attribute vec4 aData;
  attribute float aKind;
  uniform float uTime, uEnergy, uIntensity, uDpr, uReflection, uScale;
  uniform float uWeights[9];
  uniform vec2 uResolution;
  uniform vec3 uColor;
  varying vec3 vColor;
  varying float vAlpha, vSoft;
  const float PI=3.14159265359;
  float mode(float state,float m){return 1.-step(.25,abs(state-m));}
  mat3 rx(float a){float s=sin(a),c=cos(a);return mat3(1.,0.,0.,0.,c,s,0.,-s,c);}
  mat3 ry(float a){float s=sin(a),c=cos(a);return mat3(c,0.,-s,0.,1.,0.,s,0.,c);}
  mat3 rz(float a){float s=sin(a),c=cos(a);return mat3(c,s,0.,-s,c,0.,0.,0.,1.);}
  void shape(float state,out vec3 p,out float alpha,out float size){
    float idle=mode(state,0.),listen=mode(state,1.),think=mode(state,2.),speak=mode(state,3.);
    float silent=mode(state,4.),warn=mode(state,5.),error=mode(state,6.),task=mode(state,7.),done=mode(state,8.);
    float t=uTime, rnd=aData.z, phi=aData.x;
    float activity=(listen*.12+speak*.075)*uEnergy*uIntensity;
    float breath=sin(t*1.4)*(.012+listen*.012);
    float radius=(.95+listen*.04-think*.09-silent*.18+task*.015)*(1.+breath+activity);
    p=vec3(0.); alpha=1.; size=aData.w; vSoft=0.;
    vColor=uColor;
    if(aKind<.5){
      float y=aData.y, ring=sqrt(max(0.,1.-y*y));
      float wave=sin(phi*6.+y*8.+t*1.8)*sin(y*11.-t*1.1);
      float deformation=wave*(listen*(.024+uEnergy*.043)+error*.008+warn*.004+task*.012);
      float tear=pow(max(0.,sin(phi*9.+y*14.+t*2.5)),18.);
      float rr=radius+deformation+error*tear*.012+warn*tear*.006;
      p=vec3(cos(phi)*ring,y,sin(phi)*ring)*rr;
      p=ry(t*(.065+think*.12+task*.055)+.3)*rx(.15+listen*.16+task*.19)*p;
      p=rz(listen*.09+task*.10)*p;
      float edge=pow(1.-abs(p.z/rr),2.8);
      float front=smoothstep(-1.,.5,-p.z);
      alpha=(.12+.44*edge+.25*front)*(.50+rnd*.72);
      float circuit=step(.91,fract(phi*3.82+y*8.));
      float scan=exp(-pow(y-sin(t*.48)*.8,2.)*130.);
      alpha+=circuit*.12+scan*.22*(1.-silent);
      float trail=pow(max(0.,sin(aData.y*39.+phi*2.+t*.35)),18.);
      alpha+=trail*.14;
      float glint=pow(max(0.,sin(phi*4.+y*9.-t*1.4)),55.);
      alpha+=glint*.72*(.3+listen+task+warn*.22+error*.28);
      float listenBand=pow(max(0.,cos(phi*1.7+y*7.-t*.45)),22.)*listen;
      alpha+=listenBand*.72;
      size+=listenBand*1.8;
      // Alertas usam pulsos quebrados, nunca uma faixa atravessando o orb.
      float alertPulse=pow(max(0.,sin(phi*17.+y*8.+t*3.1)),24.)*(warn+error);
      alpha+=alertPulse*.5;
      size+=alertPulse*1.2;
      alpha*=1.-speak*.33;
      size*=.80+edge*.40+glint*.52;
      vColor=mix(uColor,vec3(.62,.87,1.),glint*.4*(1.-error)*(1.-warn));
      vColor=mix(vColor,vec3(1.,.71,.34),warn*glint*.6);
      vColor=mix(vColor,vec3(1.,.18,.035),error*glint);
      alpha*=1.-done*.18;
    } else if(aKind<1.5){
      float y=aData.y, rr=1.06+rnd*.38;
      p=vec3(cos(phi)*sqrt(1.-y*y),y,sin(phi)*sqrt(1.-y*y))*rr;
      p=ry(t*.04)*rx(t*.015)*p;
      p.y+=sin(t*.4+rnd*90.)*.015;
      alpha=(.12+.47*pow(max(0.,sin(t*.7+rnd*100.)),6.))*(1.-silent*.7);
      size*=.6;
    } else if(aKind<2.5){
      float band=floor(aData.y+.1), angle=phi+t*(.22+think*.65+task*.2)*(mod(band,2.)*2.-1.);
      float r=1.12+band*.035+listen*.05+sin(t+phi*5.)*listen*.018;
      p=vec3(cos(angle)*r,sin(angle)*r,0.);
      if(think>.5){p=ry(band*1.06+t*.21)*rx(.5+band*.65)*p;}
      else {p=rx(1.1+band*.09)*rz(band*.89+.2)*p;p=rz(-.23+band*.40)*p;}
      alpha=(idle*.13+listen*.6+think*.83+task*.75)*(1.-step(2.5,band));
      float dash=.32+.68*pow(.5+.5*sin(phi*21.+band),2.);
      alpha*=dash;
      float head=pow(max(0.,cos(phi-t*.5-band*2.)),45.);
      size*=.65+head*1.9+think*.25;
      alpha+=head*.6*(listen+think+task);
      vColor=mix(uColor,vec3(.65,.85,1.),head*.5);
    } else if(aKind<3.5){
      float band=aData.y, r=.10+band*.063;
      float a=phi+(mod(band,2.)*2.-1.)*t*(.06+band*.015);
      p=vec3(cos(a)*r,sin(a)*r,-.02);
      p.x+=sin(a*3.+t)*.003;
      alpha=speak*(.16+mod(band,3.)*.14);
      alpha*=.4+.6*step(.3,fract(phi*.8+band*.2));
      size*=.65;
      if(think>.5){p*=.31;alpha=.26*(1.-band/17.);size*=.8;}
      if(done>.5){p*=.94;alpha=.14*step(11.5,band)*step(band,12.5);}
    } else if(aKind<4.5){
      float x=aData.x, lane=aData.y;
      float envelope=exp(-pow(abs(x)-1.03,2.)*35.)*.36+exp(-x*x*12.)*.12;
      float osc=sin(x*77.+t*8.+lane*1.6)*(.2+uEnergy*.8);
      p=vec3(x,osc*envelope*(.2+.8*abs(lane)),-.1);
      p.y+=lane*.006;
      alpha=speak*.65;size*=.72;
      vColor=mix(uColor,vec3(.65,.88,1.),exp(-x*x*8.)*.55);
    } else if(aKind<5.5){
      p=vec3(0.,0.,-.3);vSoft=1.;
      float small=step(.5,aData.y);
      alpha=(.13+speak*.42+think*.15+task*.1)*(1.-silent*.7)*(1.-done*.7)*(1.-small*.15);
      size=mix(96.,9.,small)*(1.+uEnergy*.16)*uScale;
      vColor=mix(uColor,vec3(.58,.86,1.),speak*.5);
      if(small>.5)vColor=mix(uColor,vec3(.8,.95,1.),.35*(1.-warn-error));
    } else if(aKind<6.5){
      // Two peripheral alert beacons, never the interior particle population.
      float a=aData.y*1.15+t*.12;
      p=vec3(cos(a),sin(a),0.)*1.12;vSoft=1.;
      alpha=(warn*.55+error*.6)*(.55+.45*sin(t*2.+aData.y));
      size=11.*uScale;vColor=uColor;
    } else if(aKind<7.5){
      // Partículas internas: distribuídas no volume, com profundidade e
      // opacidade variáveis para manter o centro visível sem o solidificar.
      float y=aData.y, ring=sqrt(max(0.,1.-y*y));
      float rr=(.18+pow(aData.z,.33333)*.67)*radius;
      p=vec3(cos(phi)*ring,y,sin(phi)*ring)*rr;
      p=ry(t*.045)*rx(.11+sin(t*.35)*.035)*p;
      float center=1.-smoothstep(.03,.9,rr);
      float reveal=.28+listen*.6+think*.5+task*.4+speak*.35;
      alpha=(.035+.25*(1.-rr)+.14*center)*reveal*(0.45+aData.z*.55);
      alpha*=1.-silent*.32;
      size*=.55+center*.8;
      vColor=mix(uColor,vec3(.42,.76,1.),center*.24);
    } else if(aKind<8.5){
      // Segmented instrument rings and radial graduation marks.
      float band=floor(aData.y), detail=fract(aData.y);
      float direction=mod(band,2.)*2.-1.;
      float a=phi+t*direction*(.045+think*.11+task*.08);
      float r=1.10+band*.065+detail*.045;
      p=vec3(cos(a)*r,sin(a)*r,0.);
      float segment=step(.17,fract(phi/(2.*PI)*12.+band*.21));
      float sweep=pow(max(0.,cos(a-t*.5)),16.);
      alpha=(.16+band*.06+sweep*.55)*segment*(1.-silent*.72);
      if(band>1.5)alpha=(.38+detail*.5)*(1.-silent*.8);
      if(warn>.5||error>.5)alpha*=.55+.45*pow(.5+.5*sin(t*2.4),2.);
      if(error>.5)alpha*=step(.25,fract(phi*2.7+floor(t*3.)*.13));
      if(speak>.5)p.xy*=1.+uEnergy*.025*sin(t*3.+band);
      size*=.8+sweep*.4;
      vColor=mix(uColor,vec3(.65,.93,1.),sweep*.45*(1.-warn-error));
    } else if(aKind<9.5){
      // Nested polygonal reactor: six edges, rotating in opposite directions.
      float layer=aData.y;
      float a=phi+t*(.12+think*.4+task*.25)*(mod(layer,2.)*2.-1.);
      float sides=6.-warn*3.-error*2.;
      float facet=cos(PI/sides)/cos(mod(phi,2.*PI/sides)-PI/sides);
      float r=(.15+layer*.085)*facet*(1.+speak*uEnergy*.12);
      p=vec3(cos(a)*r,sin(a)*r,-.3);
      alpha=(.3+think*.22+task*.2)*step(.10,fract(phi/(2.*PI)*sides));
      alpha*=(1.-done)*(1.-silent*.85);
      size*=.85;
      vColor=mix(uColor,vec3(.55,.89,1.),.3*(1.-warn-error));
    } else {
      // Three separated travelling arcs, with endpoints at the perimeter.
      float band=aData.y;
      float a=phi+t*(.2+think*.5+task*.3)+band*2.*PI/3.;
      float r=.79+band*.045;
      p=vec3(cos(a)*r,sin(a)*r,-.4);
      alpha=(.23+listen*.2+think*.3+task*.3)*(1.-silent*.8);
      size*=.8;vColor=uColor;
    }
    // The same IDs stay present: inactive rings/waves return to the shell.
    float form=1.;
    if(aKind>1.5&&aKind<2.5)form=idle+listen+think+task;
    if(aKind>2.5&&aKind<3.5)form=speak+think+done;
    if(aKind>3.5&&aKind<4.5)form=speak;
    if(aKind>5.5&&aKind<6.5)form=warn+error;
    if(aKind>8.5&&aKind<9.5)form=1.-done;
    if(form<.5){
      float y=rnd*2.-1.;
      float a=phi*2.399963+aData.y*1.618+t*.065;
      p=vec3(cos(a)*sqrt(max(0.,1.-y*y)),y,sin(a)*sqrt(max(0.,1.-y*y)))*radius;
      alpha=.07+.09*(1.-abs(p.z/radius));size=.75+aData.w*.25;vSoft=0.;vColor=uColor;
    }
    p.y+=sin(t*.9)*(.022+silent*.01);
  }
  void main(){
    vec3 p=vec3(0.),tint=vec3(0.);
    float alpha=0.,size=0.,soft=0.;
    // Blend destinations of each persistent particle, rather than crossfading canvases.
    for(int i=0;i<9;i++){
      float w=uWeights[i];
      if(w>0.){
        vec3 destination;float opacity,pointSize;
        shape(float(i),destination,opacity,pointSize);
        p+=destination*w;alpha+=opacity*w;size+=pointSize*w;
        tint+=vColor*w;soft+=vSoft*w;
      }
    }
    vColor=tint;vSoft=soft;
    float t=uTime,rnd=aData.z;
    float depth=3.8/(3.8+p.z*.32);
    p.xy*=depth;
    float refFade=1.;
    if(uReflection>.5){
      refFade=exp(-max(0.,p.y+.92)*2.8)*.12;
      p.y=-1.35-(p.y+1.35)*.16;
      p.x+=sin(p.y*190.+t*1.3+rnd*5.)*.012;
      size*=1.15;alpha*=refFade;
    }
    float aspect=uResolution.x/uResolution.y;
    float frameScale=min(.62,aspect*.66);
    gl_Position=vec4(p.x*frameScale/aspect,p.y*frameScale+.14,0.,1.);
    // Thicker particle sprites; keep the large soft core lights at their original size.
    float thickness=mix(1.65,1.,vSoft);
    gl_PointSize=max(1.5*uDpr,size*uDpr*thickness*(1.-vSoft*.15));
    vAlpha=alpha*(.6+uIntensity*.55)*mix(1.15,1.,vSoft);
    if(vAlpha<.001){gl_Position=vec4(3.,3.,0.,1.);gl_PointSize=1.;}
  }`;
  const fragment = `
  precision mediump float;
  varying vec3 vColor;varying float vAlpha,vSoft;
  void main(){
    vec2 p=gl_PointCoord*2.-1.;float r=dot(p,p);if(r>1.)discard;
    float shape=mix(exp(-r*4.5)*.7+exp(-r*18.)*.3,exp(-r*5.)*.55+exp(-r*35.)*.45,vSoft);
    float a=shape*vAlpha;
    gl_FragColor=vec4(vColor*a,a);
  }`;
  let seed=13041;
  const rand=()=>{seed=(seed*1664525+1013904223)>>>0;return seed/4294967296;};
  function geometry(high){
    seed=13041; const d=[],k=[];
    const point=(a,b,c,s,kind)=>{d.push(a,b,c,s);k.push(kind);};
    const lat=high?194:136,lon=high?360:250;
    for(let i=1;i<lat;i++){
      const theta=i/lat*Math.PI;const n=Math.floor(lon*Math.sin(theta));
      for(let j=0;j<n;j++){
        if(rand()<.055)continue;
        const ph=(j/n+(i%2)*.5/n)*Math.PI*2+(rand()-.5)*.009;
        point(ph,Math.cos(theta)+(rand()-.5)*.003,rand(),.66+Math.pow(rand(),5)*1.9,0);
      }
    }
    for(let i=0;i<(high?5200:2200);i++){const a=rand()*Math.PI*2,y=rand()*2-1;point(a,y,rand(),.42+Math.pow(rand(),4)*1.35,1);}
    for(let b=0;b<3;b++)for(let j=0;j<(high?1800:1050);j++)point(j/(high?1800:1050)*Math.PI*2,b,rand(),.86+rand()*.78,2);
    for(let b=0;b<16;b++)for(let j=0;j<(high?1500:900);j++)point(j/(high?1500:900)*Math.PI*2,b,rand(),.66+rand()*.76,3);
    for(let lane=-2;lane<=2;lane++)for(let j=0;j<(high?1900:1200);j++)point(-1.35+j/(high?1900:1200)*2.7,lane/2,rand(),.9+rand()*.95,4);
    // Volume interno: três camadas de poeira em profundidades diferentes,
    // responsáveis pelo núcleo preenchido e pela sensação de esfera sólida.
    for(let i=0;i<(high?5200:2200);i++){
      const a=rand()*Math.PI*2, y=rand()*2-1;
      point(a,y,rand(),.34+Math.pow(rand(),4)*1.1,7);
    }
    point(0,0,0,1,5);point(0,1,0,1,5);point(0,-1,0,1,6);point(0,1,0,1,6);
    const detail=high?1200:720;
    for(let band=0;band<2;band++)for(let j=0;j<detail;j++)point(j/detail*Math.PI*2,band,rand(),1.2,8);
    for(let tick=0;tick<72;tick++)for(let j=0;j<6;j++)point(tick/72*Math.PI*2,2+j/7,rand(),tick%6===0?1.7:1.0,8);
    for(let layer=0;layer<3;layer++)for(let j=0;j<(high?600:360);j++)point(j/(high?600:360)*Math.PI*2,layer,rand(),1.3,9);
    for(let band=0;band<3;band++)for(let j=0;j<240;j++)point(j/240*.65,band,rand(),1.5,10);
    return {data:new Float32Array(d),kinds:new Float32Array(k)};
  }
  const cache={};
  const palettes=[[.025,.49,1],[.015,.57,1],[.005,.52,1],[.02,.55,1],[.025,.42,.88],[1,.57,.20],[1,.045,.012],[.40,.16,1],[.015,.78,.86]];
  class NexusOrb{
    constructor(canvas,{state=0,quality='normal',intensity=.7}={}){
      this.canvas=canvas;this.state=state;this.intensity=intensity;this.speed=1;this.energy=null;this.visible=true;this.time=0;this.color=palettes[state].slice();this.destroyed=false;
      this.weights=new Float32Array(9);this.weights[state]=1;
      this.weightVelocity=new Float64Array(9);
      this.completion=canvas.parentNode?.querySelector('svg.completion, svg');
      this.gl=canvas.getContext('webgl',{alpha:true,antialias:false,premultipliedAlpha:false,powerPreference:'default'});
      if(!this.gl){this.fallback();return;}
      this.high=quality==='high';this.setup();
      this.observer=new ResizeObserver(()=>this.resize());this.observer.observe(canvas);this.resize();
      canvas.addEventListener('webglcontextlost',e=>{e.preventDefault();this.lost=true;});
      canvas.addEventListener('webglcontextrestored',()=>{this.lost=false;this.setup();this.resize();});
    }
    fallback(){const el=document.createElement('div');el.className='no-webgl';el.textContent='Ative a aceleração gráfica do navegador para ver as partículas 3D.';this.canvas.after(el);this.fallbackEl=el;}
    setup(){
      const gl=this.gl;
      const compile=(type,src)=>{const shader=gl.createShader(type);gl.shaderSource(shader,src);gl.compileShader(shader);if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS))throw new Error(gl.getShaderInfoLog(shader));return shader;};
      const vs=compile(gl.VERTEX_SHADER,vertex),fs=compile(gl.FRAGMENT_SHADER,fragment);
      const program=gl.createProgram();gl.attachShader(program,vs);gl.attachShader(program,fs);gl.linkProgram(program);
      if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw new Error(gl.getProgramInfoLog(program));
      gl.deleteShader(vs);gl.deleteShader(fs);this.program=program;gl.useProgram(program);
      const geo=cache[this.high]||(cache[this.high]=geometry(this.high));this.count=geo.kinds.length;this.buffers=[];
      const attr=(name,data,size)=>{const buffer=gl.createBuffer();this.buffers.push(buffer);gl.bindBuffer(gl.ARRAY_BUFFER,buffer);gl.bufferData(gl.ARRAY_BUFFER,data,gl.STATIC_DRAW);const loc=gl.getAttribLocation(program,name);gl.enableVertexAttribArray(loc);gl.vertexAttribPointer(loc,size,gl.FLOAT,false,0,0);};
      attr('aData',geo.data,4);attr('aKind',geo.kinds,1);
      this.u={};for(const n of ['Time','Energy','Intensity','Dpr','Reflection','Resolution','Color','Scale'])this.u[n]=gl.getUniformLocation(program,'u'+n);
      this.u.Weights=gl.getUniformLocation(program,'uWeights[0]');
      gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE);gl.disable(gl.DEPTH_TEST);gl.clearColor(0,0,0,0);
    }
    resize(){if(!this.gl||this.lost)return;const rect=this.canvas.getBoundingClientRect();if(rect.width<1||rect.height<1)return;
      this.dpr=Math.min(devicePixelRatio||1,this.high?2:1.6);this.width=rect.width;this.height=rect.height;
      this.canvas.width=Math.round(rect.width*this.dpr);this.canvas.height=Math.round(rect.height*this.dpr);this.gl.viewport(0,0,this.canvas.width,this.canvas.height);
    }
    setState(state){if(typeof state==='string')state=NexusOrb.states.indexOf(state);if(!Number.isInteger(state)||state<0||state>8)throw new RangeError('Estado inválido');this.state=state;return this;}
    advanceTransition(dt){
      // Analytic critically damped spring. Retargeting preserves position AND velocity.
      const omega=4.6,decay=Math.exp(-omega*dt);
      for(let i=0;i<9;i++){
        const target=i===this.state?1:0,x=this.weights[i]-target,v=this.weightVelocity[i],c=v+omega*x;
        this.weights[i]=target+(x+c*dt)*decay;
        this.weightVelocity[i]=(v-omega*c*dt)*decay;
      }
      let settled=true;
      for(let i=0;i<9;i++)if(Math.abs(this.weights[i]-(i===this.state?1:0))>1e-5||Math.abs(this.weightVelocity[i])>1e-5)settled=false;
      if(settled){this.weights.fill(0);this.weights[this.state]=1;this.weightVelocity.fill(0);}
      for(let channel=0;channel<3;channel++){
        this.color[channel]=0;
        for(let i=0;i<9;i++)this.color[channel]+=palettes[i][channel]*this.weights[i];
      }
    }
    setEnergy(level){this.energy=level==null?null:Math.max(0,Math.min(1,Number(level)||0));return this;}
    render(dt,paused=false){
      if(!this.gl||this.lost||!this.visible||this.destroyed)return;
      if(!paused){const step=Math.min(dt,.06)*this.speed;this.time+=step;this.advanceTransition(step);}
      if(this.completion)this.completion.style.opacity=String(Math.pow(this.weights[8],4));
      const t=this.time;const simulated=.16+.45*Math.pow(.5+.5*Math.sin(t*4.3)*Math.sin(t*1.73),2)+.2*Math.pow(.5+.5*Math.sin(t*9.2),6);
      const gl=this.gl,u=this.u;gl.useProgram(this.program);gl.clear(gl.COLOR_BUFFER_BIT);
      gl.uniform1f(u.Time,t);gl.uniform1fv(u.Weights,this.weights);gl.uniform1f(u.Energy,this.energy===null?simulated:this.energy);gl.uniform1f(u.Intensity,this.intensity);gl.uniform1f(u.Dpr,this.dpr);gl.uniform1f(u.Scale,Math.min(this.width,this.height)/320);gl.uniform2f(u.Resolution,this.width,this.height);gl.uniform3fv(u.Color,this.color);
      gl.uniform1f(u.Reflection,1);gl.drawArrays(gl.POINTS,0,this.count);
      gl.uniform1f(u.Reflection,0);gl.drawArrays(gl.POINTS,0,this.count);
    }
    destroy(){this.observer?.disconnect();if(this.gl){for(const b of this.buffers||[])this.gl.deleteBuffer(b);this.gl.deleteProgram(this.program);}this.fallbackEl?.remove();this.destroyed=true;}
  }
  NexusOrb.states=['idle','listening','processing','speaking','silent','warning','error','working','complete'];
  NexusOrb.palettes=palettes;
  window.NexusOrb=NexusOrb;
})();
