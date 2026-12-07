"use strict";
const $ = id => document.getElementById(id);
const colors = {
  black: ["Чёрный", "#0b6448", "#def4e9"],
  brown: ["Коричневый", "#80431a", "#fce9d4"],
  red: ["Красный", "#ae211f", "#ffe4e2"]
};
const number = n => n.toLocaleString("ru-RU", {minimumFractionDigits: 2, maximumFractionDigits: 2});
const escapeText = s => String(s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
const fmt = n => String(n).padStart(2, "0");
const unit = 16, X = x => 280 + unit*x, Y = y => 254 - unit*y;
function drawGrid() {
  let grid = '<rect x="64" y="38" width="432" height="432" rx="3" fill="#edf4ef" stroke="#d3dfd8"/>';
  for(let k=-13;k<=13;k++){
    if(k%5===0){
      grid += `<path d="M${X(k)},38v432 M64,${Y(k)}h432" stroke="${k===0 ? "#84adc1" : "#cadad3"}"/>
        <text x="${X(k)}" y="489" text-anchor="middle">${k}</text>
        <text x="54" y="${Y(k)+4}" text-anchor="end">${k}</text>`;
    }
    for(let j=-13;j<=13;j++){
      grid += `<rect x="${X(j)-2.88}" y="${Y(k)-2.88}" width="5.76" height="5.76" rx=".6" fill="#aabeb4"/>`;
    }
  }
  $("map").innerHTML = `<g fill="#4e6c62" font-size="13">${grid}
    <text x="280" y="23" text-anchor="middle">+Y</text><text x="505" y="258">+X</text></g>
    <g id="wires"></g><g id="points"></g><g id="labels"></g>`;
}
function drawMap(towers){
  const pts = towers.map(t=>({x:X(t.x),y:Y(t.y)}));
  let wires="", labels="", points='<circle cx="280" cy="254" r="8" fill="#fff" stroke="#1170b0" stroke-width="2.5"/><circle cx="280" cy="254" r="3" fill="#1170b0"/>';
  const boxes = [];
  const w=162, h=72;
  for (const [i,t] of towers.entries()){
    const {x,y}=pts[i];
    if (i>0){
      const p=pts[i-1], tilt=Math.atan2(y-p.y,x-p.x);
      for (const off of [-5,-1.7,1.7,5]){
        const a=-off*Math.sin(tilt), b=off*Math.cos(tilt);
        wires+=`<path d="M${p.x+a},${p.y+b}L${x+a},${y+b}" stroke="#527974" stroke-width="1.7"/>`;
      }
    }
    points+=`<circle cx="${x}" cy="${y}" r="5.7" fill="#133d36" stroke="white" stroke-width="1.8"/>`;
    let best=Infinity,left,top;
    for(let u=6;u<=554-w;u+=7)for(let v=5;v<=505-h;v+=7){
      const dx=Math.max(u-x,0,x-u-w),dy=Math.max(v-y,0,y-v-h);
      const distance=Math.hypot(dx,dy);
      if(distance<16)continue;
      if(boxes.some(b=>Math.abs(b.u-u)<w+5 && Math.abs(b.v-v)<h+5))continue;
      if([...pts,{x:280,y:254}].some(p=>p.x>=u-10 && p.x<=u+w+10 && p.y>=v-10 && p.y<=v+h+10))continue;
      const cost=distance+0.25*Math.hypot(x-u-w/2,y-v-h/2);
      if(cost<best){best=cost;left=u;top=v;}
    }
    boxes.push({u:left,v:top});
    const ax=Math.max(left+6,Math.min(left+w-6,x)),ay=Math.max(top+6,Math.min(top+h-6,y));
    wires+=`<path d="M${x},${y}L${ax},${ay}" stroke="#294f43" stroke-width="1.4" stroke-dasharray="3 2"/>`;
    labels+=`<g transform="translate(${left},${top})">
      <rect width="${w}" height="${h}" fill="white" rx="7" stroke="#b9d1c5"/>
      <text x="9" y="17" font-size="13" font-weight="650" fill="#19382f">Опора ${escapeText(t.id)}</text>`;
    for (const n of [2,1,3,4]){
      const r=t.rows.find(a=>a.number===n);
      const [,fg,bg]=r ? colors[r.color] : ["","#667873","#eef1ef"];
      const lx=[2,3].includes(n)?6:83,ly=n<=2?22:46;
      labels+=`<rect x="${lx}" y="${ly}" width="73" height="21" fill="${bg}" rx="4"/>
        <text x="${lx+36.5}" y="${ly+14}" font-size="10.7" font-weight="600" text-anchor="middle" fill="${fg}">${n} ${r?escapeText(r.state):'—'}</text>`;
    }
    labels+="</g>";
  }
  $("points").innerHTML=points;
  $("wires").innerHTML=wires;
  $("labels").innerHTML=labels;
}
let previous = "";
function results(records) {
  const key = JSON.stringify(records);
  if (key === previous) return;

  const towers = [];
  for (const row of records) {
    let tower = towers.find(t => t.id === row.id);
    if (!tower) {
      tower = {id: row.id, x: row.x, y: row.y, rows: []};
      towers.push(tower);
    }
    tower.rows.push(row);
  }
  towers.sort((a, b) => Number(a.id) - Number(b.id));
  $("towers").textContent = towers.length + " / 3";
  $("count").textContent = records.length + " / 12";
  for (const color of Object.keys(colors)) {
    $(color).textContent = records.filter(item => item.color === color).length;
  }

  let html = "";
  for (const tower of towers) {
    html += `<tr class="opora"><th colspan="3">
      Опора ${escapeText(tower.id)}
      <span>X = ${number(tower.x)} м, Y = ${number(tower.y)} м</span>
    </th></tr>`;
    tower.rows.sort((a, b) => a.number - b.number);
    for (const item of tower.rows) {
      const color = colors[item.color][0];
      html += `<tr>
        <td>${item.number}</td>
        <td>${color}</td>
        <td class="${item.color}">${escapeText(item.state)}</td>
      </tr>`;
    }
  }
  $("list").innerHTML = html || '<tr><td colspan="3">Пока нет данных</td></tr>';
  drawMap(towers);
  previous = key;
}

let busy=false, generation=0;
const buttons=Array.from(document.querySelectorAll("button[data-cmd]"));
function display(d){
  $("link").textContent="Связь есть"; $("link").className="link online";
  $("status").textContent=d.status;
  $("elapsed").textContent=fmt(Math.floor(d.elapsed/60))+":"+fmt(d.elapsed%60);
  for(const b of buttons){
    const cmd=b.dataset.cmd;
    b.disabled=busy || (cmd==="start"?d.running:!d.running || d.pending==="kill" || (cmd==="stop" && !!d.pending));
  }
  results(d.records);
}
async function request(cmd="state"){
  const id=++generation;
  const action=cmd!=="state";
  if(action){
    busy=true;
    buttons.forEach(b=>b.disabled=true);
    $("err").textContent="";
  }
  try{
    const controller=new AbortController();
    const timeout=setTimeout(()=>controller.abort(),3000);
    const options={signal:controller.signal};
    if(action)Object.assign(options,{method:"POST",headers:{"X-LEP":"1"}});
    const res=await fetch("/api/"+cmd,options);
    if(id!==generation)return;
    const data=await res.json();
    clearTimeout(timeout);
    if(!res.ok && res.status!==409)throw Error(data.error||res.statusText);
    busy=false;
    display(data);
  }catch(e){
    if(id!==generation)return;
    busy=false;
    $("link").textContent="Нет связи";$("link").className="link offline";
    if(action)$("err").textContent="Команда не подтверждена. Проверьте состояние миссии.";
    buttons.forEach(b=>b.disabled=true);
  }
}
buttons.forEach(b=>b.addEventListener("click",()=>request(b.dataset.cmd)));
drawGrid();
async function poll(){
  if(!busy)await request();
  setTimeout(poll,350);
}
poll();
