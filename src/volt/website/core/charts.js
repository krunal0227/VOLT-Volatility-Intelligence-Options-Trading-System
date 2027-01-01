function chart(id,rows,series,formatter,settings={}){
  const canvas=$(id),ctx=canvas.getContext("2d"),tip=canvas.nextElementSibling;
  const values=rows.flatMap(row=>series.map(s=>row[s])).filter(Number.isFinite);
  if(!values.length){canvas.parentElement.textContent="No values for this period.";return}
  let width,height,point=null,frame=null;
  const background=document.createElement("canvas");
  const domain=rows.map(row=>settings.strikes?row.strike:Date.parse(row.date));
  const spanX=domain.at(-1)-domain[0]||1;
  function draw(){
    const box=canvas.getBoundingClientRect(),ratio=Math.min(window.devicePixelRatio||1,2);
    width=box.width;height=box.height;
    if(!width||!height||!values.length)return;
    ctx.setTransform(ratio,0,0,ratio,0,0);
    const left=width<420?52:62,top=12,bottom=height-28,right=width-14;
    const low=Math.min(...values),high=Math.max(...values),span=high-low||1;
    const step=10**Math.floor(Math.log10(span/4));
    const gap=[1,2,2.5,5,10].map(x=>x*step).find(x=>x>=span/4);
    const min=Math.floor(low/gap)*gap,max=Math.max(min+gap,Math.ceil(high/gap)*gap);
    const x=i=>left+(right-left)*(domain[i]-domain[0])/spanX;
    const y=v=>bottom-(v-min)/(max-min)*(bottom-top);
    if(!frame){
    canvas.width=width*ratio;canvas.height=height*ratio;
    ctx.scale(ratio,ratio);
    ctx.font="11px -apple-system, sans-serif";ctx.fillStyle="#81899b";ctx.textBaseline="middle";
    ctx.textAlign="right";
    for(let v=min;v<=max+gap/10;v+=gap){
      ctx.strokeStyle="#e9ecf3";ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(left,y(v));ctx.lineTo(right,y(v));ctx.stroke();
      ctx.fillText(formatter(v),left-10,y(v));
    }
    const count=Math.min(width<480?4:7,rows.length);
    for(let i=0;i<count;i++){
      const fraction=i/Math.max(1,count-1);
      const tick=domain[0]+spanX*fraction;
      const text=settings.strikes?num(tick,0):new Date(tick).toLocaleDateString("en-US",{month:"short",year:"2-digit",timeZone:"UTC"});
      ctx.textAlign=i===0?"left":i===count-1?"right":"center";
      ctx.fillText(text,left+(right-left)*fraction,height-10);
    }
    series.forEach((field,j)=>{
      let started=false;ctx.beginPath();
      rows.forEach((row,i)=>{
        if(!Number.isFinite(row[field])){started=false;return}
        if(!started){ctx.moveTo(x(i),y(row[field]));started=true}else ctx.lineTo(x(i),y(row[field]));
      });
      ctx.strokeStyle=colors[j];ctx.lineWidth=j===0?2.25:1.8;ctx.lineJoin="round";ctx.lineCap="round";
      ctx.setLineDash(j===1?[5,5]:[]);ctx.stroke();ctx.setLineDash([]);
      if(j===0&&settings.fill){
        const fill=ctx.createLinearGradient(0,top,0,bottom);
        fill.addColorStop(0,"rgba(35,89,200,.22)");fill.addColorStop(1,"rgba(35,89,200,.015)");
        ctx.lineTo(right,bottom);ctx.lineTo(left,bottom);ctx.closePath();ctx.fillStyle=fill;ctx.fill();
      }
    });
    background.width=canvas.width; background.height=canvas.height;
    background.getContext("2d").drawImage(canvas,0,0);
    frame=true;
    } else {
      ctx.drawImage(background,0,0,width,height);
    }
    if(point!==null){
      const row=rows[point],at=x(point);
      ctx.strokeStyle="#a4a9bc";ctx.setLineDash([3,4]);ctx.beginPath();ctx.moveTo(at,top);ctx.lineTo(at,bottom);ctx.stroke();ctx.setLineDash([]);
      series.forEach((field,j)=>{if(!Number.isFinite(row[field]))return;ctx.beginPath();ctx.arc(at,y(row[field]),4,0,Math.PI*2);ctx.fillStyle=colors[j];ctx.fill();ctx.strokeStyle="#fff";ctx.stroke()});
      const display=settings.tooltip||formatter;
      tip.innerHTML="<b>"+(settings.strikes?"Strike "+num(row.strike,0):date(row.date))+"</b>"+series.map((field,j)=>'<div><span>'+settings.labels[j]+'</span>'+display(row[field])+'</div>').join("");
      tip.hidden=false;tip.style.left=Math.max(0,Math.min(width-tip.offsetWidth,at+14+tip.offsetWidth>width?at-tip.offsetWidth-14:at+14))+"px";
      tip.style.top="12px";
    }else tip.hidden=true;
  }
  canvas.onpointermove=e=>{const x=e.clientX-canvas.getBoundingClientRect().left;const left=width<420?52:62;
    const target=domain[0]+(x-left)/(width-14-left)*spanX;
    let lo=0,hi=domain.length-1;
    while(lo<hi){
      const mid=Math.floor((lo+hi)/2);
      if(domain[mid]<target)lo=mid+1;else hi=mid;
    }
    const nearest=lo>0&&target-domain[lo-1]<domain[lo]-target?lo-1:lo;
    if(point!==nearest){point=nearest;draw()}
  };
  canvas.onpointerleave=canvas.onblur=()=>{point=null;draw()};
  canvas.onkeydown=e=>{if(["ArrowRight","ArrowLeft"].includes(e.key)){e.preventDefault();point=Math.min(rows.length-1,Math.max(0,(point??0)+(e.key==="ArrowRight"?1:-1)));draw()}};
  const resize=new ResizeObserver(()=>{frame=null;draw()});resize.observe(canvas);chartCleanup.push(()=>resize.disconnect());draw();
}
