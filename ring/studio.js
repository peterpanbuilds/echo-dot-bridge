// Offline editor. All previews and exports pass through compile().
const $ = id => document.getElementById(id);
const data = JSON.parse($('frames').textContent);
const frameMs = 50, tau = 2*Math.PI;
const cap = Math.round(220*BUILD.level/100);
const pad = v => v.toString(16).padStart(2,'0').toUpperCase();
const hex = rgb => rgb.map(x=>pad(Math.round(Math.max(0,Math.min(cap,x))))).join('');
const rgb = color => color.match(/../g).map(x=>parseInt(x,16));
const wrap = i => ((i%12)+12)%12;
const circle = fn => Array.from({length:12},(_,i)=>fn(i));
const black = '000000';
const clone = x => JSON.parse(JSON.stringify(x));
const modes = ['library','paint','sound'];
const sliders = ['brightness','angle','speed','trail'];
const motion = matchMedia('(prefers-reduced-motion: reduce)');
const paintSeed = ['F79765','FFE3AC',black,black,'57DFD6','65ABFF','7455DF','65ABFF',
                   '57DFD6',black,black,'FFE3AC'];
const sample = Array.from({length:76},(_,i)=>Math.round(100*Math.max(...[
  [7,.7],[14,.52],[27,.92],[33,.74],[50,.38],[55,.88],[65,.62]
].map(([center,height])=>height*Math.exp(-(((i-center)/2.6)**2))))));
for(const d of Object.values(data)){
  d.frames = d.text.trim().split('\n').map(row=>row.split(':')[1].split(',').map(rgb));
}
let en = false;
const tr = (zh,english) => en ? english : zh;
function defaults(key) {
  const effect = {key,brightness:100,angle:0,speed:100,trail:0,tint:null,mirror:false};
  if(key==='paint') Object.assign(effect,{colors:[...paintSeed],pattern:'hold'});
  if(key==='sound') Object.assign(effect,{levels:[...sample]});
  return effect;
}
function mode(key){ return key==='paint'||key==='sound' ? key : 'library'; }
function display(key){
  if(key==='paint') return tr('手绘灯环','Custom ring');
  if(key==='sound') return tr('音频律动','Audio pulse');
  return tr(data[key].cn,data[key].en);
}
function swatch(c){
  return c.tint || data[c.key]?.color || (c.key==='sound'?'69CAFF':'FFAE86');
}
function rawFrames(c){
  if(mode(c.key)==='library') return data[c.key].frames;
  const sound = c.key==='sound';
  const count = sound ? c.levels.length+1 : 60;
  return Array.from({length:count},(_,idx)=>{
    const t=idx/(count-1), angle=12*t;
    const amp = sound ? (c.levels[idx] || 0)/100 : 0;
    const fade = Math.min(1,(idx+1)/3,(count-1-idx)/(sound?1:4));
    return circle(pos=>{
      const i=wrap(pos-BUILD.offset);
      if(sound){
        const distance=Math.min(i,12-i);
        const power=amp**.7 * Math.min(1,Math.max(0,1+5.8*amp-distance));
        return [60+120*amp,200,255].map(x=>cap*x/255*power*fade);
      }
      let gain=fade, offset=i;
      if(c.pattern==='spin') offset=wrap(i-angle);
      if(c.pattern==='breath') gain*=.08+.92*Math.sin(Math.PI*t)**2;
      if(c.pattern==='pulse') gain*=.08+.92*Math.sin(tau*t)**6;
      const left=Math.floor(offset), blend=offset-left;
      const a=rgb(c.colors[left]), b=rgb(c.colors[wrap(left+1)]);
      return a.map((x,j)=>cap/255*gain*(x*(1-blend)+b[j]*blend));
    });
  });
}
function compile(c){
  const source=rawFrames(c);
  const length=Math.max(2,Math.round(source.length*100/c.speed));
  const tint=c.tint && rgb(c.tint);
  const rows=[];
  for(let n=0;n<length;n++){
    if(n===length-1){rows.push(circle(()=>black));break}
    let index=Math.round(n*(source.length-1)/(length-1));
    // Preserve short beats even if the new sample grid skips their peak.
    if(c.key==='sound'&&length<source.length){
      const end=Math.round((n+1)*(source.length-1)/(length-1));
      for(let k=index+1;k<end;k++)if(c.levels[k]>c.levels[index])index=k;
    }
    rows.push(circle(i=>{
      const at=wrap((c.mirror?-1:1)*(i-c.angle-BUILD.offset)+BUILD.offset);
      const color=[...source[index][at]];
      for(let k=1;k<=Math.min(index,c.trail);k++){
        const prev=source[index-k][at];
        for(let j=0;j<3;j++)color[j]=Math.max(color[j],prev[j]*(1-k/(c.trail+1)));
      }
      const level=c.brightness/100;
      return hex(tint ? tint.map(x=>x/255*Math.max(...color)*level) : color.map(x=>x*level));
    }));
  }
  return rows;
}
function serialize(rows){return rows.map(r=>frameMs+':'+r.join(',')+'\n').join('')}
function blobUrl(text,type='text/plain'){return URL.createObjectURL(new Blob([text],{type}))}
function download(text,name,type){
  const a=document.createElement('a');
  a.href=blobUrl(text,type);a.download=name;
  document.body.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(a.href),30000);
}

// Cache the unlit speaker. Only the light and the ticks vary per frame.
const canvas=document.querySelector('.stage canvas'), ctx=canvas.getContext('2d');
const mini=$('mini').querySelector('canvas');
function refreshMini(){
  $('mini').hidden=canvas.getBoundingClientRect().bottom>82;
  if(!$('mini').hidden)mini.getContext('2d').drawImage(canvas,0,0,184,184);
}
addEventListener('scroll',refreshMini,{passive:true});
addEventListener('resize',refreshMini);
$('miniPlay').onclick=()=>play(!playing);
$('up').onclick=()=>window.scrollTo(0,0);
const model=document.createElement('canvas');
model.width=model.height=960;
const face=model.getContext('2d');
face.setTransform(2.5,0,0,2.5,480,480);
function disk(x,y,r,fill){
  face.fillStyle=fill;face.beginPath();face.arc(x,y,r,0,tau);face.fill();
}
function finish(a,b){
  const gradient=face.createLinearGradient(-110,-145,85,145);
  gradient.addColorStop(0,a);gradient.addColorStop(1,b);return gradient;
}
face.shadowColor='#000b';face.shadowBlur=46;face.shadowOffsetY=29;
disk(0,2,154,'#10151b');
face.shadowBlur=0;face.shadowOffsetY=0;
disk(0,0,155,finish('#65707b','#20252d'));
disk(0,0,153,finish('#313e49','#060b0e'));
disk(0,0,148,'#475661');
disk(0,0,139,finish('#11151a','#323841'));
disk(0,0,137,finish('#3c444b','#13171c'));
for(let i=0;i<6;i++)disk(101*Math.cos((i+.5)*tau/6),101*Math.sin((i+.5)*tau/6),1.9,'#090d12');
disk(0,0,2,'#070c11');
for(const [x,y,char] of [[0,-73,'+'],[73,0,'●'],[0,73,'−'],[-73,0,'⊘']]){
  disk(x,y+1,22,'#ffffff16');disk(x,y-1,22,'#0c1016');
  disk(x,y,20.8,finish('#444d55','#151a21'));
  face.fillStyle='#c4cbd1';face.textAlign='center';face.textBaseline='middle';
  face.font=(char==='●'?'12':'24')+'px system-ui';face.fillText(char,x,y);
}
function render(colors){
  ctx.setTransform(2.5,0,0,2.5,480,480);ctx.clearRect(-192,-192,384,384);
  ctx.drawImage(model,-192,-192,384,384);
  for(let i=0;i<60;i++){
    const a=i*tau/60-Math.PI/2;
    ctx.strokeStyle=i%5===0?'#a8cfddaa':'#b1d8e144';ctx.lineWidth=1;
    ctx.beginPath();ctx.moveTo(172*Math.cos(a),172*Math.sin(a));
    const r=i%5===0?178:174;ctx.lineTo(r*Math.cos(a),r*Math.sin(a));ctx.stroke();
  }
  colors.forEach((color,i)=>{
    const values=rgb(color),p=Math.max(...values)/220;
    if(!p)return;
    const a=i*tau/12-Math.PI/2;
    const tone=values.map(v=>Math.round(Math.min(255,1.12*v/p)));
    function arc(width,alpha,shadow,fill){
      const ink='rgba('+fill.join(',')+','+alpha+')';
      ctx.beginPath();ctx.arc(0,0,144,a-.258,a+.258);
      ctx.lineWidth=width;ctx.strokeStyle=ink;ctx.shadowColor=ink;ctx.shadowBlur=shadow;ctx.stroke();
    }
    arc(10,p**.66,54,tone);
    arc(7,p**.8,12,tone.map(x=>Math.round(x+.25*(255-x))));
    ctx.shadowBlur=0;
  });
}

// Editing a clip never mutates a snapshot in the mix.
const call=['connect','listen','speak','listen','finish'].map(defaults);
const demo=['focus','ponder','speak','happy','love','finish'].map(defaults);
let mix=clone(demo);
let current=defaults('aurora');
const drafts={paint:defaults('paint'),sound:defaults('sound'),library:current};
let compiled=[], timeline=[], frame=0, start=0, handle=0, playing=false, looping=false;
let view='single', displayed=-1, erase=false, history=[], audioGeneration=0;
function mark(el,on){ el.setAttribute('aria-pressed',String(on)); }
function nameOfFile(c){
  const standard=mode(c.key)==='library'&&JSON.stringify(c)===JSON.stringify(defaults(c.key));
  return 'fx_dot_'+c.key+(standard?'':'_custom')+'.animation';
}
function label(){
  $('lang').textContent=tr('English','简体中文');
  $('pause').textContent=playing?tr('暂停','Pause'):tr('播放','Play');
  $('miniPlay').textContent=$('pause').textContent;
  $('miniName').textContent=display(current.key);
  mark($('loop'),looping);
  mark($('quick'),view==='demo');mark($('session'),view==='call');mark($('mixPlay'),view==='mix');
  for(const b of document.querySelectorAll('[data-key]')){
    b.lastChild.textContent=display(b.dataset.key);
    mark(b,current.key===b.dataset.key);
  }
  $('name').textContent=display(current.key);
  $('hint').textContent=current.key==='paint'?tr('编号从正上方起，按顺时针排列。','Numbered clockwise from the top.'):
    current.key==='sound'?tr('光弧宽度和亮度跟随音频强弱。','Arc width and brightness follow the signal.'):
    current.tint ? tr('自定义配色 · 结尾自动熄灭','Custom tint · ends dark') : tr(data[current.key].zh,data[current.key].desc);
  $('count').textContent=compiled.length+tr(' 帧',' frames');
  $('source').textContent=(current.levels?.join()===sample.join()?tr('合成示例','Synthetic demo'):tr('本地响度曲线','Local envelope'))+
    ' · '+((current.levels?.length||0)*.05).toFixed(2)+' s';
}
function reflect(){
  const tab=mode(current.key);
  modes.forEach(k=>{mark($(k),tab===k);$(k+'Panel').hidden=k!==tab});
  for(const k of sliders)$(k).value=current[k];
  $('brightnessOut').textContent=current.brightness+'%';
  $('angleOut').textContent=wrap(current.angle+BUILD.offset)*30+'°';
  $('speedOut').textContent=(current.speed/100).toFixed(2)+'×';
  $('trailOut').textContent=current.trail*frameMs+' ms';
  $('mirror').checked=current.mirror;
  $('tint').value='#'+swatch(current);
  mark($('natural'),!current.tint);
  for(const b of document.querySelectorAll('.swatch'))mark(b,current.tint===b.dataset.color);
  if(tab==='paint'){
    $('pattern').value=current.pattern;mark($('erase'),erase);
    $('undo').disabled=!history.length;
    [...$('segments').children].forEach((b,i)=>b.style.setProperty('--color','#'+current.colors[i]));
  }
  if(tab==='sound'){
    $('meter').replaceChildren(...current.levels.map(v=>{
      const b=document.createElement('b');b.style.height=v+'%';return b;
    }));
  }
  if($('save').hasAttribute('href'))URL.revokeObjectURL($('save').href);
  $('save').href=blobUrl(serialize(compiled));
  $('save').download=nameOfFile(current);
  label();
}
function draw(){
  const slot=timeline[frame];
  if(displayed!==slot.id){
    if(view!=='single'){history=[];erase=false}
    displayed=slot.id;current=slot.clip;compiled=slot.rows;reflect();
    [...$('clips').children].forEach((b,i)=>b.classList.toggle('active',view==='mix'&&i===slot.id));
  }
  render(slot.rows[slot.j]);$('seek').value=frame;
  $('clock').textContent=((frame+1)*.05).toFixed(2)+' / '+(timeline.length*.05).toFixed(2)+' s';
  $('miniTime').textContent=$('clock').textContent;
  refreshMini();
  if(current.key==='sound'){
    const pos=slot.j/(slot.rows.length-1)*current.levels.length;
    [...$('meter').children].forEach((b,i)=>b.classList.toggle('past',i<=pos));
  }
}
function tick(t){
  if(!playing)return;
  let n=Math.max(0,Math.floor((t-start)/frameMs));
  if(n>=timeline.length){
    if(!looping){frame=timeline.length-1;play(false);return}
    n%=timeline.length;start=t-n*frameMs;
  }
  if(n!==frame){frame=n;draw()}
  handle=requestAnimationFrame(tick);
}
function play(on){
  cancelAnimationFrame(handle);playing=on;
  if(on&&frame===timeline.length-1)frame=0;
  start=performance.now()-frame*frameMs;
  draw();label();
  if(on)handle=requestAnimationFrame(tick);
}
function load(clips,kind='single',autoplay=!motion.matches,position=null){
  view=kind;displayed=-1;
  timeline=clips.flatMap((clip,id)=>{
    const rows=compile(clip);
    return rows.map((_,j)=>({clip,id,rows,j}));
  });
  $('seek').max=timeline.length-1;
  frame=Math.round((position??(autoplay?0:.4))*(timeline.length-1));
  play(autoplay);
}
function select(clip,auto=!motion.matches){
  audioGeneration++;
  $('notice').textContent='';history=[];erase=false;
  drafts[mode(clip.key)]=clip;
  load([clip],'single',auto);
}
function edit(change){
  audioGeneration++;
  $('notice').textContent='';
  const clip={...current,...change};
  drafts[mode(clip.key)]=clip;
  const slot=timeline[frame], pos=slot.j/(slot.rows.length-1);
  const playNow=playing && view==='single';
  load([clip],'single',playNow,pos===1 ? .4 : pos);
}
for(const [key,d] of Object.entries(data)){
  const b=document.createElement('button');b.dataset.key=key;b.className='choice';
  const dot=document.createElement('i');dot.className='dot';dot.style.setProperty('--swatch','#'+d.color);
  b.append(dot,document.createElement('span'));
  b.onclick=()=>select(defaults(key));$(d.group).append(b);
}
for(const id of modes)$(id).onclick=()=>select(drafts[id],false);
for(const id of sliders)$(id).oninput=()=>edit({[id]:Number($(id).value)});
$('mirror').onchange=()=>edit({mirror:$('mirror').checked});
$('natural').onclick=()=>edit({tint:null});
$('tint').oninput=()=>edit({tint:$('tint').value.slice(1).toUpperCase()});
for(const color of ['FFA269','FFD86A','8DF3BC','4ECFF2','858CFF','D796FF','FF719B']){
  const b=document.createElement('button');
  b.className='swatch';b.dataset.color=color;b.setAttribute('aria-label','#'+color);
  b.style.setProperty('--color','#'+color);
  b.onclick=()=>edit({tint:color});
  $('tone').insertBefore(b,$('tint'));
}
$('reset').onclick=()=>{
  const c=defaults(current.key);
  if(c.key==='sound')c.levels=current.levels;
  if(c.key==='paint')c.colors=current.colors;
  select(c,false);
};
$('session').onclick=()=>{audioGeneration++;history=[];load(call,'call',true)};
$('pause').onclick=()=>play(!playing);
$('replay').onclick=()=>{frame=0;play(true)};
$('step').onclick=()=>{frame=(frame+1)%timeline.length;play(false)};
$('seek').oninput=()=>{frame=Number($('seek').value);play(false)};
$('loop').onclick=()=>{looping=!looping;label();if(looping&&!playing)play(true)};
$('lang').onclick=()=>{
  en=!en;document.documentElement.lang=en?'en':'zh-CN';$('notice').textContent='';
  showMix();displayed=-1;draw();
};
function paint(colors){
  history.push(current.colors);if(history.length>60)history.shift();
  edit({colors,tint:null});
}
function paintOne(i){
  const colors=[...current.colors];
  colors[i]=erase?black:$('brush').value.slice(1).toUpperCase();
  paint(colors);
}
// A click addresses the physical segment under the pointer. In paint mode
// invert rotation, mirror, and the nearest source step of a spinning pattern.
canvas.onclick=e=>{
  const box=canvas.getBoundingClientRect();
  const x=(e.clientX-box.left)/box.width-.5, y=(e.clientY-box.top)/box.height-.5;
  const r=Math.hypot(x,y);
  if(r<.29||r>.49)return;
  const i=wrap(Math.round(Math.atan2(x,-y)*12/tau));
  play(false);
  if(current.key!=='paint'){
    edit({angle:wrap(i-BUILD.offset)});
    return;
  }
  const slot=timeline[frame];
  const position=slot.j===slot.rows.length-1 ? .4 : slot.j/(slot.rows.length-1);
  const spin=current.pattern==='spin'?Math.round(position*59)*12/59:0;
  const brush=(current.mirror?-1:1)*(i-current.angle-BUILD.offset)-spin;
  paintOne(wrap(Math.round(brush)));
};
circle(i=>{
  const b=document.createElement('button');b.textContent=i+1;
  b.onclick=()=>paintOne(i);
  $('segments').append(b);
});
$('pattern').onchange=()=>edit({pattern:$('pattern').value});
$('erase').onclick=()=>{erase=!erase;mark($('erase'),erase)};
$('brush').oninput=()=>{erase=false;mark($('erase'),false)};
$('fill').onclick=()=>paint(circle(()=>$('brush').value.slice(1).toUpperCase()));
$('clear').onclick=()=>paint(circle(()=>black));
$('undo').onclick=()=>{if(history.length)edit({colors:history.pop(),tint:null})};

// Decode only an explicit file selection. Retain integer energy levels, never samples.
$('loadAudio').onclick=()=>$('audio').click();
$('sample').onclick=()=>select(defaults('sound'));
async function energy(file){
  if(!file.size||file.size>8000000)throw Error();
  const ac=new OfflineAudioContext(1,1,16000);
  const buffer=await ac.decodeAudioData(await file.arrayBuffer());
  const stride=Math.round(buffer.sampleRate/20);
  const n=Math.min(240,Math.ceil(buffer.length/stride));
  if(n<3)throw Error();
  const sums=Array(n).fill(0);
  for(let ch=0;ch<buffer.numberOfChannels;ch++){
    const pcm=buffer.getChannelData(ch);
    for(let i=0;i<Math.min(n*stride,pcm.length);i++)sums[Math.floor(i/stride)]+=pcm[i]*pcm[i];
  }
  const rms=sums.map(v=>Math.sqrt(v/(stride*buffer.numberOfChannels)));
  const ref=Math.max(.025,[...rms].sort((a,b)=>b-a)[Math.floor(n*.05)]);
  return rms.map(v=>Math.round(100*Math.min(1,Math.max(0,(v-.003)/ref))));
}
$('audio').onchange=async e=>{
  const file=e.target.files[0];e.target.value='';if(!file)return;
  const id=++audioGeneration;
  $('notice').textContent=tr('正在提取节奏…','Reading audio…');
  try{
    const levels=await energy(file);
    if(id!==audioGeneration)return;
    select({...defaults('sound'),levels});
    if(!levels.some(Boolean))$('notice').textContent=tr('这段音频接近静音，灯环将保持熄灭。','Near silence. The ring stays dark.');
  }catch{
    if(id===audioGeneration)$('notice').textContent=tr('请换用 8 MB 以内、至少 0.15 秒的短音频，建议 WAV。','Choose audio of at least 0.15 seconds, up to 8 MB. Try WAV.');
  }finally{
    if(id===audioGeneration&&$('notice').textContent.endsWith('…'))$('notice').textContent='';
  }
};

function showMix(){
  let total=0;$('clips').replaceChildren();
  mix.forEach((clip,i)=>{
    const b=document.createElement('button');
    b.style.setProperty('--swatch','#'+swatch(clip));
    const label=document.createElement('span'), duration=compile(clip).length*frameMs/1000;
    label.textContent=String(i+1).padStart(2,'0');
    b.append(label,document.createTextNode(display(clip.key)));
    b.onclick=()=>select(clone(clip));
    $('clips').append(b);total+=duration;
  });
  $('mixTime').textContent=mix.length+'/8 · '+total.toFixed(2)+' s';
  for(const k of ['pop','empty','mixSave','mixPlay'])$(k).disabled=!mix.length;
  $('append').disabled=mix.length>=8;
}
function updateMix(next){
  if(view==='mix')select(clone(current),false);
  mix=next;showMix();
}
$('append').onclick=()=>{
  if(mix.length>=8)return;
  updateMix([...mix,clone(current)]);
  $('notice').textContent=tr('已加入下方编排','Added to the mix below')+' · '+mix.length+'/8';
};
$('quick').onclick=()=>{
  window.scrollTo(0,0);audioGeneration++;history=[];load(demo,'demo',true);
};
$('mixPlay').onclick=()=>{
  window.scrollTo(0,0);audioGeneration++;history=[];load(mix,'mix',true);
};
$('pop').onclick=()=>updateMix(mix.slice(0,-1));
$('empty').onclick=()=>updateMix([]);
$('mixSave').onclick=()=>download(serialize(mix.flatMap(compile)),'fx_dot_mix.animation');

// The recipe schema accepts only known data fields. Never evaluate imported text.
function check(ok){if(!ok)throw Error('Invalid recipe')}
function between(x,lo,hi){return Number.isInteger(x)&&x>=lo&&x<=hi}
function isRGB(s){return typeof s==='string'&&/^[0-9A-F]{6}$/.test(s)}
function checkedClip(x){
  check(x && typeof x.key==='string' &&
        (Object.hasOwn(data,x.key)||x.key==='sound'||x.key==='paint'));
  const shape=defaults(x.key);
  check(Object.keys(x).length===Object.keys(shape).length &&
        Object.keys(shape).every(k=>Object.hasOwn(x,k)));
  check(between(x.brightness,1,100)&&between(x.angle,0,11)&&between(x.speed,50,200)&&
        x.speed%5===0&&between(x.trail,0,6)&&typeof x.mirror==='boolean'&&
        (x.tint===null||isRGB(x.tint)));
  if(x.key==='paint'){
    check(Array.isArray(x.colors)&&x.colors.length===12&&x.colors.every(isRGB));
    check(['hold','spin','breath','pulse'].includes(x.pattern));
  }
  if(x.key==='sound')check(Array.isArray(x.levels)&&between(x.levels.length,3,240)&&
                           x.levels.every(v=>between(v,0,100)));
  return {...shape,...x};
}
$('recipe').onclick=()=>{
  const title=$('title').value.trim()||'Dot';
  const text=JSON.stringify({version:1,build:BUILD,title,current,mix},null,2);
  download(text,'dot-'+title.replace(/[^\p{L}\p{N} _-]/gu,'_')+'.json','application/json');
};
$('readRecipe').onclick=()=>$('json').click();
$('json').onchange=async e=>{
  const file=e.target.files[0];e.target.value='';if(!file)return;
  try{
    check(file.size<=65536);
    const x=JSON.parse(await file.text());
    check(x.version===1&&x.build.level===BUILD.level&&x.build.offset===BUILD.offset);
    check(typeof x.title==='string'&&x.title.length<=36&&Array.isArray(x.mix)&&x.mix.length<=8);
    const next=x.mix.map(checkedClip), clip=checkedClip(x.current);
    $('title').value=x.title;mix=next;showMix();select(clip,false);
    $('recipeNote').textContent=tr('配方已载入','Recipe loaded')+' · '+x.title;
  }catch{
    $('recipeNote').textContent=tr('配方无效或生成参数不同。现有内容保持不变。','Invalid recipe or build mismatch. Kept your work.');
  }
};
showMix();
select(current,false);
