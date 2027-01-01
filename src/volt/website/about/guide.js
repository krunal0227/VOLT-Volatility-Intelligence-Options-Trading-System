function about(){
  const m=db.markets.SPX, s=db.spx[0], end=m.ledger.at(-1);
  $("content").innerHTML=`
    <section class="hero">
      <div class="hero-copy">
        <div class="eyebrow">SPX options · 2021–2023</div>
        <h2>Can volatility<br><em>beat cash?</em></h2>
        <p>Can we profit when our forecast differs from the volatility priced into options? Across 60 trades, the strategy finished <strong>${money(-end.excess)} behind cash.</strong></p>
        <div class="hero-actions"><button class="primary" id="walk">Follow the research ${icon("arrow")}</button>
        <button data-page="overview">Explore results ${icon("right")}</button></div>
      </div>
      <figure class="terrain">
        <div class="replayTitle">SPX · Historical volatility surface</div>
        <canvas id="wave" tabindex="0" aria-label="SPX volatility by strike and expiry. Use the arrow keys to inspect points."></canvas>
        <div class="replay">
          <button id="replayToggle" type="button">▶ Play</button>
          <input id="quarter" type="range" min="0" aria-label="Surface date">
          <output id="asOf" for="quarter"></output>
        </div>
        <figcaption><span id="surfaceReadout">SPX IV · ${date(db.surfaces.at(-1)[0])}</span><button data-page="volatility">Explore surface ${icon("arrow")}</button></figcaption>
      </figure>
    </section>
    <div class="strip">${[["Option records","15.6M"],["Annual return",pct(s.annual_return)],["Cash return",pct(db.spx.find(r=>r.name==="cash").annual_return)],["Trading costs",money(s.fees)]].map(([label,value])=>`<div><span>${label}</span><strong>${value}</strong></div>`).join("")}</div>
    <section id="story">
      <div class="guide-intro"><div><div class="eyebrow">Project walkthrough</div><h2>From quote to outcome</h2></div>
      <p>Start with the question or jump to any step. Each chapter links to the data behind it.</p></div>
      <div class="guide-grid">
        <div class="chapters" aria-label="Research steps">${lessons.map(([title],i)=>`<button data-step="${i}"><span>${String(i+1).padStart(2,"0")}</span>${title}</button>`).join("")}</div>
        <article id="lesson" tabindex="-1"></article>
      </div>
    </section>
    <section class="case">
      <div><div class="eyebrow">January 4–12, 2021</div><h2>One trade, start to finish</h2>
      <p>The forecast was 9.50% against 20.51% implied. The strategy sold a straddle for $16,150 and bought it back for $17,360. The hedge reduced the loss to $1,139.76 relative to cash after costs.</p>
      <button class="primary" data-trade="0">Inspect this trade ${icon("arrow")}</button></div>
      <div class="case-data">${facts([["Forecast",pct(m.trades[0].forecast)],["Implied",pct(m.trades[0].implied)],["Strike","3,700"],["P&L vs cash",colored(m.trades[0].pnl,n=>money(n,2))]])}</div>
    </section>
    <section class="story"><div><div class="eyebrow">The result</div><h2>What did cash earn?</h2>
    <p>Both accounts started at $1 million. The distance between the lines shows how much the strategy gained or lost versus cash. Cash finished ahead despite the trading account's positive return.</p>${link("performance","Compare strategies")}</div>
    <div class="card">${plot("projectEquity",["SPX strategy","Cash benchmark"])}</div></section>`;
  const chapter=$("lesson");
  function selectStep(index,focus=false){
    const [name,title,view,label,...paragraphs]=lessons[index];
    for(const item of $("story").querySelectorAll("[data-step]")){
      item.setAttribute("aria-current",Number(item.dataset.step)===index?"step":"false");
    }
    chapter.innerHTML=`<div class="eyebrow">Step ${index+1} of ${lessons.length} · ${name}</div><h2>${title}</h2>
      ${paragraphs.map(([topic,copy])=>`<h3>${topic}</h3><p>${copy}</p>`).join("")}
      ${index===3?payoffMarkup():""}
      ${index===9?'<button class="secondary" data-trade="0">See the fills and costs</button>':""}
      <div class="lesson-actions">${link(view,label)}
      <div class="actions"><button class="secondary" id="previous" ${index===0?"disabled":""}>Back</button>
      <button class="primary" id="advance">${index===lessons.length-1?"Start over":"Next step"} ${icon("arrow")}</button></div></div>`;
    $("previous").onclick=()=>selectStep(index-1,true);
    $("advance").onclick=()=>selectStep((index+1)%lessons.length,true);
    if(index===3)bindPayoff();
    if(focus){chapter.focus({preventScroll:true});chapter.scrollIntoView({block:"start"})}
  }
  $("story").onclick=e=>{
    const button=e.target.closest("[data-step]");
    if(button)selectStep(Number(button.dataset.step),true);
  };
  selectStep(0);
  $("walk").onclick=()=>$("story").scrollIntoView({behavior:matchMedia("(prefers-reduced-motion: reduce)").matches?"instant":"smooth"});
  chart("projectEquity",m.ledger,["equity","cash"],x=>"$"+num(x/1000,0)+"k",{labels:["Strategy","Cash"],fill:true,tooltip:n=>money(n,2)});
  drawSurface();
}

function payoffMarkup(){
  return `<div class="payoff"><div class="row"><label for="settle">Index at expiry</label><output id="settled"></output></div>
    <input id="settle" type="range" min="3750" max="4250" value="4000" step="5">
    <canvas id="payoffCurve" aria-label="Long straddle profit at expiry, with break-even points at 3900 and 4100"></canvas>
    <div class="row"><span>Buyer’s profit before costs</span><strong id="payoffValue" aria-live="polite"></strong></div></div>`;
}

function bindPayoff(){
  const canvas=$("payoffCurve"),ctx=canvas.getContext("2d");
  function update(){
    const level=Number($("settle").value),profit=(Math.abs(level-4000)-100)*100;
    $("settled").textContent=num(level,0);
    $("payoffValue").innerHTML=colored(profit);
    const w=canvas.clientWidth,h=canvas.clientHeight,d=Math.min(devicePixelRatio,2);
    canvas.width=w*d;canvas.height=h*d;ctx.scale(d,d);
    const x=v=>20+(w-40)*(v-3750)/500, y=v=>h-32-(v+100)*(h-48)/250;
    ctx.strokeStyle="#9da6b9";ctx.beginPath();ctx.moveTo(0,y(0));ctx.lineTo(w,y(0));ctx.stroke();
    ctx.font="12px system-ui";ctx.fillStyle="#475570";ctx.textAlign="center";
    for(const v of [3900,4000,4100])ctx.fillText(num(v,0),x(v),h-8);
    ctx.lineWidth=3;
    for(const [a,b] of [[3750,3900],[3900,4000],[4000,4100],[4100,4250]]){
      ctx.strokeStyle=a===3750||b===4250?"#176955":"#bc4b34";
      ctx.beginPath();ctx.moveTo(x(a),y(Math.abs(a-4000)-100));ctx.lineTo(x(b),y(Math.abs(b-4000)-100));ctx.stroke();
    }
    ctx.beginPath();ctx.arc(x(level),y(profit/100),6,0,Math.PI*2);ctx.fillStyle="#142143";ctx.fill();
  }
  $("settle").oninput=update;update();
}

function drawSurface(){
  const canvas=$("wave"),ctx=canvas.getContext("2d");
  const dates=[...new Set(db.surfaces.filter(r=>r[7]).map(r=>r[0]))].sort();
  const slider=$("quarter"),toggle=$("replayToggle"),label=$("surfaceReadout");
  slider.max=slider.value=String(dates.length-1);
  slider.value=slider.max;
  let sample,curves,min,max,original,timer;
  function stop(){
    clearInterval(timer);timer=null;toggle.textContent="▶ Play";
  }
  function loadQuarter(){
    const stamp=dates[+slider.value];
    const rows=db.surfaces.filter(r=>r[0]===stamp&&r[7]);
    curves=[...new Set(rows.map(r=>r[1]))].sort((a,b)=>a-b)
      .map(day=>rows.filter(r=>r[1]===day).sort((a,b)=>a[2]-b[2]));
    sample=curves.flat();
    const iv=sample.map(r=>r[3]);
    min=Math.min(...iv);max=Math.max(...iv);
    original="IV range "+pct(min)+" – "+pct(max);
    $("asOf").textContent=date(stamp);
    slider.setAttribute("aria-valuetext",date(stamp));
    selected=-1;draw();
  }
  slider.oninput=()=>{stop();loadQuarter()};
  toggle.onclick=()=>{
    if(timer)return stop();
    if(slider.value===slider.max){slider.value="0";loadQuarter()}
    toggle.textContent="Ⅱ Pause";
    timer=setInterval(()=>{
      slider.stepUp();loadQuarter();
      if(slider.value===slider.max)stop();
    },1100);
  };
  canvas.onfocus=canvas.onpointerdown=stop;
  chartCleanup.push(stop);
  let points=[],selected=-1;
  const backdrop=document.createElement("canvas");
  function highlight(index){
    selected=index;
    ctx.clearRect(0,0,canvas.clientWidth,canvas.clientHeight);
    ctx.drawImage(backdrop,0,0,canvas.clientWidth,canvas.clientHeight);
    if(index<0){label.textContent=original;return}
    const [x,y]=points[index],row=sample[index];
    ctx.strokeStyle="#cfff58";ctx.lineWidth=1;ctx.beginPath();ctx.arc(x,y,11,0,Math.PI*2);ctx.stroke();
    ctx.fillStyle="#eeff95";ctx.beginPath();ctx.arc(x,y,5,0,Math.PI*2);ctx.fill();
    label.textContent=num(row[2],0)+" strike · "+row[1]+"d · "+pct(row[3])+" IV";
  }
  canvas.onpointermove=e=>{
    const box=canvas.getBoundingClientRect();
    const distances=points.map(([x,y])=>Math.hypot(x-e.clientX+box.left,y-e.clientY+box.top));
    const nearest=Math.min(...distances);
    const index=nearest<30?distances.indexOf(nearest):-1;
    if(index!==selected)highlight(index);
  };
  canvas.onpointerleave=canvas.onblur=()=>highlight(-1);
  canvas.onkeydown=e=>{
    if(e.key==="ArrowRight"||e.key==="ArrowLeft"){
      e.preventDefault();
      highlight(Math.max(0,Math.min(points.length-1,selected+(e.key==="ArrowRight"?1:-1))));
    }
  };
  function draw(){
    const w=canvas.clientWidth,h=canvas.clientHeight,d=Math.min(devicePixelRatio,2);
    canvas.width=w*d;canvas.height=h*d;ctx.scale(d,d);
    const grid=curves.map((row,i)=>row.map((r,k)=>{
      const z=i/Math.max(1,curves.length-1), u=k/(row.length-1);
      const v=(r[3]-min)/(max-min||1);
      return [w*(.075+.66*u+.19*z),h*(.69-.24*z+.15*u-.39*v)];
    }));
    points=grid.flat();
    const color=ctx.createLinearGradient(0,0,w,0);
    color.addColorStop(0,"#cfff58");color.addColorStop(.45,"#40ffdd");color.addColorStop(1,"#ac95ff");
    for(let i=grid.length-1;i>=0;i--){
      const line=grid[i];
      ctx.beginPath();line.forEach(p=>ctx.lineTo(...p));
      if(i>0){
        grid[i-1].slice().reverse().forEach(p=>ctx.lineTo(...p));
        ctx.fillStyle=color;ctx.globalAlpha=.12;ctx.fill();
        ctx.beginPath();line.forEach(p=>ctx.lineTo(...p));
      }
      ctx.lineWidth=1.6;ctx.strokeStyle=color;ctx.globalAlpha=.55+.45*(1-i/grid.length);ctx.stroke();
      if(i>0){
        ctx.lineWidth=.75;ctx.globalAlpha=.4;
        line.forEach((p,k)=>{
          const next=grid[i-1][Math.round(k*(grid[i-1].length-1)/(line.length-1))];
          ctx.beginPath();ctx.moveTo(...p);ctx.lineTo(...next);ctx.stroke();
        });
      }
      ctx.globalAlpha=1;
      for(const p of line){ctx.beginPath();ctx.arc(...p,1.6,0,2*Math.PI);ctx.fillStyle=color;ctx.fill()}
    }
    ctx.fillStyle="#c1d1ed";ctx.font="12px system-ui";
    ctx.fillText("Lower strikes",w*.04,h*.95);ctx.textAlign="right";ctx.fillText("Higher strikes",w*.96,h*.95);
    ctx.fillText("Longer expiries",w*.96,h*.13);
    backdrop.width=canvas.width;backdrop.height=canvas.height;
    backdrop.getContext("2d").drawImage(canvas,0,0);
    highlight(selected);
  }
  loadQuarter();
  const observer=new ResizeObserver(draw);observer.observe(canvas);
  chartCleanup.push(()=>observer.disconnect());
}
