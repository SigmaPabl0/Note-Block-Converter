"""Graphical build map (a single HTML file): top view, scrolling, zoom, tooltips."""
import json
from .layout import Layout, BLOCKS

COLORS = {  # colour of the instrument block on the map
    "dirt": "#8b5a2b", "planks": "#c19a5b", "sand": "#e5d28a", "cobblestone": "#7d7d7d", "glass": "#bfe9f0",
    "wool": "#f2f2f2", "clay": "#a4a9b8", "gold block": "#f5d442", "packed ice": "#8ab6ee",
    "bone block": "#e8e3c8", "iron block": "#d8d8d8", "soul sand": "#5a4636", "pumpkin": "#e08a1e",
    "emerald block": "#2fd36a", "hay bale": "#d6b032", "glowstone": "#f7e08a",
    "waxed copper block": "#d8814f", "waxed exposed copper block": "#c48a6a", "waxed weathered copper block": "#5aa88b",
    "waxed oxidized copper block": "#3fb8a6", "stone": "#6b6b6b",
}

HTML = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Build map</title>
<style>
body{margin:0;font:14px system-ui,sans-serif;background:#1b1b1b;color:#ddd}
#bar{position:sticky;top:0;z-index:5;background:#262626;padding:8px 12px;display:flex;gap:16px;align-items:center;flex-wrap:wrap;border-bottom:1px solid #444}
#wrap{overflow:auto;height:calc(100vh - 92px)} canvas{display:block}
#tip{position:fixed;pointer-events:none;background:#000d;color:#fff;padding:6px 8px;border-radius:6px;font-size:13px;display:none;white-space:pre}
.sw{display:inline-block;width:12px;height:12px;border:1px solid #000;margin:0 4px 0 10px;vertical-align:-2px}
#legend{padding:4px 12px;background:#202020;border-bottom:1px solid #333;font-size:12px}
input[type=number]{width:70px}
</style></head><body>
<div id="bar"><b>Build map</b>
<label>Zoom <input id="zoom" type="range" min="6" max="40" value="16"></label>
<label>Go to time (s) <input id="gt" type="number" min="0" value="0"> <button id="go">Show</button></label>
<label>Lane (floor) <select id="lane"></select></label><span id="info"></span></div>
<div id="legend"></div>
<div id="wrap"><canvas id="c"></canvas></div><div id="tip"></div>
<script>
const D=__DATA__;
const cv=document.getElementById('c'),ctx=cv.getContext('2d'),tip=document.getElementById('tip'),wrap=document.getElementById('wrap');
let Z=16;const X0=D.bbox[0],Z0=D.bbox[2],W=D.bbox[3]-X0+1,H=D.bbox[5]-Z0+1;
let SEL=1,VIS=[],idx=new Map();
function rebuild(){VIS=D.cells.filter(c=>c.ln===0||c.ln===SEL);idx=new Map();VIS.forEach(c=>{const k=c.x+','+c.z;if(!idx.has(k))idx.set(k,[]);idx.get(k).push(c)})}
const sel=document.getElementById('lane');for(let i=1;i<=D.lanes;i++){const o=document.createElement('option');o.value=i;o.textContent=(i-1===D.cart?'Floor '+i+': minecart track':'Floor '+i+': lane');sel.appendChild(o)}
sel.onchange=()=>{SEL=+sel.value;draw()};
const col=m=>D.colors[m]||'#888';
function mmss(t){const s=t/10;return Math.floor(s/60)+':'+(s%60).toFixed(1).padStart(4,'0')}
document.getElementById('info').textContent='Lanes: '+(D.lanes-(D.cart>=0?1:0))+(D.cart>=0?' · minecart: floor '+(D.cart+1):'')+' · note blocks: '+D.notes+' · total start delay: '+(D.lead/10).toFixed(1)+' s';
document.getElementById('legend').innerHTML='Square colour = instrument block: '+Object.entries(D.colors).map(([k,v])=>'<span class="sw" style="background:'+v+'"></span>'+k).join('')+
 '<span class="sw" style="background:#444"></span>repeater (arrow = signal direction, number = delay) <span class="sw" style="background:#c33"></span>dust <span class="sw" style="background:#3c6"></span>start button <span class="sw" style="background:#f5c542"></span>powered rail <span class="sw" style="background:#4aa3ff"></span>detector rail <span class="sw" style="background:#ff5a5a"></span>activator rail <span class="sw" style="background:#999"></span>rail. Circle = note block (number = clicks); ring in a square = note block on top of a conductor.';
function draw(){
 rebuild();
 cv.width=W*Z;cv.height=H*Z;ctx.fillStyle='#303030';ctx.fillRect(0,0,cv.width,cv.height);
 ctx.font=Math.max(7,Z*0.55)+'px sans-serif';ctx.textAlign='center';ctx.textBaseline='middle';
 const px=c=>(c.x-X0)*Z, pz=c=>(c.z-Z0)*Z;
 for(const c of VIS){ if(c.k==='sup'){ctx.fillStyle=col(c.m);ctx.fillRect(px(c)+1,pz(c)+1,Z-2,Z-2);} }
 for(const c of VIS){
  const x=px(c),z=pz(c);
  if(c.k==='rep'){ctx.fillStyle='#444';ctx.fillRect(x+1,z+1,Z-2,Z-2);ctx.fillStyle='#ddd';ctx.beginPath();
    const m=Z/2,q=Z*0.28;
    if(c.dx===1){ctx.moveTo(x+m+q,z+m);ctx.lineTo(x+m-q,z+m-q);ctx.lineTo(x+m-q,z+m+q);}
    else if(c.dx===-1){ctx.moveTo(x+m-q,z+m);ctx.lineTo(x+m+q,z+m-q);ctx.lineTo(x+m+q,z+m+q);}
    else if(c.dz===1){ctx.moveTo(x+m,z+m+q);ctx.lineTo(x+m-q,z+m-q);ctx.lineTo(x+m+q,z+m-q);}
    else{ctx.moveTo(x+m,z+m-q);ctx.lineTo(x+m-q,z+m+q);ctx.lineTo(x+m+q,z+m+q);}
    ctx.fill(); if(Z>=14){ctx.fillStyle='#fc6';ctx.fillText(c.d,x+Z*0.5,z+Z*0.5+(Z>=14?Z*0.05:0));}}
  else if(c.k==='cond'){ctx.fillStyle=col(c.m);ctx.fillRect(x+1,z+1,Z-2,Z-2);ctx.strokeStyle='#000';ctx.strokeRect(x+1.5,z+1.5,Z-3,Z-3);}
  else if(c.k==='dust'){ctx.fillStyle='#c33';ctx.fillRect(x+Z*0.3,z+Z*0.3,Z*0.4,Z*0.4);}
  else if(c.k==='btn'){ctx.fillStyle='#3c6';ctx.fillRect(x+1,z+1,Z-2,Z-2);}
  else if(c.k==='rail'){ctx.fillStyle='#999';ctx.fillRect(x+Z*0.4,z,Z*0.2,Z);}
  else if(c.k==='prail'||c.k==='drail'||c.k==='arail'){ctx.fillStyle=c.k==='prail'?'#f5c542':c.k==='drail'?'#4aa3ff':'#ff5a5a';ctx.fillRect(x+Z*0.2,z+1,Z*0.6,Z-2);}
 }
 for(const c of VIS){
  if(c.k==='note'||c.k==='top'){
   const x=px(c)+Z/2,z=pz(c)+Z/2;ctx.beginPath();
   if(c.k==='top'){ctx.arc(x,z,Z*0.36,0,7);ctx.lineWidth=2;ctx.strokeStyle='#000';ctx.stroke();ctx.lineWidth=1;
     ctx.fillStyle='#000';if(Z>=12)ctx.fillText(c.v,x,z);}
   else{ctx.arc(x,z,Z*0.4,0,7);ctx.fillStyle='#111';ctx.fill();ctx.strokeStyle='#fff';ctx.stroke();ctx.fillStyle='#fff';if(Z>=12)ctx.fillText(c.v,x,z);}
  }}
 ctx.fillStyle='#fff';ctx.textAlign='left';ctx.font='bold '+Math.max(10,Z*0.8)+'px sans-serif';
 ctx.fillText('Lane '+SEL+' (floor '+SEL+') · start on the left →',(0.2-X0)*Z,(2-Z0-1.4)*Z);ctx.fillText('Start staircase and button (green) at the top left',(D.bbox[0]-X0+0.5)*Z,(D.bbox[2]-Z0-1.2)*Z>0?(D.bbox[2]-Z0-1.2)*Z:Z);
 ctx.textAlign='center';
}
function find(e){const r=cv.getBoundingClientRect();const x=Math.floor((e.clientX-r.left)/Z)+X0,z=Math.floor((e.clientY-r.top)/Z)+Z0;
 const cs=(idx.get(x+','+z)||[]).slice();const pr={top:0,note:1,cond:2,rep:3,prail:3,drail:3,arail:3,rail:4,btn:2,dust:5,sup:6};
 cs.sort((a,b)=>(pr[a.k]??9)-(pr[b.k]??9));return cs[0]}
cv.addEventListener('mousemove',e=>{const c=find(e);if(!c){tip.style.display='none';return}
 let t='';
 if(c.k==='note'||c.k==='top')t=c.l+'\nblock under the note block: '+c.m+'\nclicks: '+c.v+'\ntime: '+mmss(c.t+D.lead);
 else if(c.k==='cond')t='conductor: '+c.m;else if(c.k==='rep')t='repeater, delay '+c.d;
 else if(c.k==='sup')t='support block: '+c.m;else if(c.k==='dust')t='redstone dust';else if(c.k==='btn')t='start button';else if(c.k==='rail')t='rail';else if(c.k==='prail')t='powered rail (redstone block under it, except the start one)';else if(c.k==='drail')t='detector rail: starts the melody';else if(c.k==='arail')t='activator rail: ejects the player';else{tip.style.display='none';return}
 tip.textContent=t+'\ncoordinates x='+c.x+' z='+c.z;tip.style.left=(e.clientX+14)+'px';tip.style.top=(e.clientY+14)+'px';tip.style.display='block'});
cv.addEventListener('mouseleave',()=>tip.style.display='none');
document.getElementById('zoom').oninput=e=>{Z=+e.target.value;draw()};
document.getElementById('go').onclick=()=>{const t=(+document.getElementById('gt').value)*10;
 const cs=D.cells.filter(c=>c.k==='cond'&&c.t!==undefined&&c.t+D.lead>=t&&c.ln===SEL).sort((a,b)=>a.t-b.t)[0];
 if(cs){wrap.scrollTo((cs.x-X0)*Z-200,(cs.z-Z0)*Z-200)}};
draw();
</script></body></html>"""


def make_map(lay: Layout, path: str, n_lanes: int):
    cells, lane_starts = [], {}
    for (x, y, z), b in lay.grid.items():
        if b.kind in ("floor", "stone", "inj", "idust", "scaf", "trap", "obs", "torch", "rcv"):
            continue
        c = dict(x=x, z=z, y=y, ln=b.lane + 1 if b.lane >= 0 else 0)
        if b.kind == "rep":
            c.update(k="rep", dx=b.dx, dz=b.dz, d=b.delay)
        elif b.kind == "cond":
            c.update(k="cond", m=b.mat)
        elif b.kind == "dust":
            c.update(k="dust")
        elif b.kind == "button":
            c.update(k="btn")
        elif b.kind in ("rail", "prail", "drail", "arail"):
            c.update(k=b.kind)
        elif b.kind == "rsb":
            continue
        elif b.kind == "support":
            c.update(k="sup", m=b.mat)
        elif b.kind == "note":
            below = lay.grid.get((x, y - 1, z))
            c.update(k="top" if (below is not None and below.kind == "cond") else "note", m=b.mat, v=b.value, t=b.tick, l=b.label)
        cells.append(c)
    # conductor time: not needed from the neighbouring note block; for navigation we use the nearest note block tick
    notes = {(c["x"], c["z"]): c for c in cells if c["k"] in ("note", "top")}
    for c in cells:
        if c["k"] == "cond":
            for dz in (0, -1, 1):
                n = notes.get((c["x"], c["z"] + dz))
                if n:
                    c["t"] = n["t"]; break
    starts = []
    if lay.beta:                       # BETA: the map shows times in redstone ticks (1/10 s)
        for c in cells:
            if "t" in c:
                c["t"] = c["t"] / 2
    data = dict(bbox=lay.bbox, cells=cells, colors=COLORS, lanes=n_lanes, cart=lay.cart_level, lead=(lay.lead / 2 if lay.beta else lay.lead),
                notes=sum(1 for c in cells if c["k"] in ("note", "top")), laneStarts=starts)
    html = HTML.replace("__DATA__", json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
