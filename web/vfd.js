// Original 5-column dot patterns for the wireless readout. Each byte is a
// column, low bit first. Lower-case descenders use the eighth row.
const vfdFont={
 " ":"0000000000","!":"00005f0000",'"':"0007000700","#":"147f147f14","$":"242a7f2a12","%":"2313086462","&":"3649552250","'":"0005030000",
 "(":"001c224100",")":"0041221c00","*":"14083e0814","+":"08083e0808",",":"0080600000","-":"0808080808",".":"0000606000","/":"2010080402",
 "0":"3e5149453e","1":"00427f4000","2":"4261514946","3":"2141454b31","4":"1814127f10","5":"2745454539","6":"3c4a494930","7":"0171090503","8":"3649494936","9":"064949291e",
 ":":"0000363600",";":"0080660000","<":"0814224100","=":"1414141414",">":"0041221408","?":"0201510906","@":"324979413e",
 A:"7e1111117e",B:"7f49494936",C:"3e41414122",D:"7f4141221c",E:"7f49494941",F:"7f09090901",G:"3e4149497a",H:"7f0808087f",I:"00417f4100",J:"2040413f01",K:"7f08142241",L:"7f40404040",M:"7f020c027f",N:"7f0408107f",O:"3e4141413e",P:"7f09090906",Q:"3e4151215e",R:"7f09192946",S:"2649494932",T:"01017f0101",U:"3f4040403f",V:"1f2040201f",W:"3f4038403f",X:"6314081463",Y:"0708700807",Z:"6151494543",
 "[":"007f414100","\\":"0204081020","]":"0041417f00","^":"0402010204","_":"4040404040","`":"0001020400",
 a:"2054545478",b:"7f48444438",c:"3844444420",d:"384444487f",e:"3854545418",f:"087e090102",g:"98a4a4a478",h:"7f08040478",i:"00447d4000",j:"4084807d00",k:"7f10284400",l:"00417f4000",m:"7c04180478",n:"7c08040478",o:"3844444438",p:"fc28242418",q:"18242428fc",r:"7c08040408",s:"4854545420",t:"043f444020",u:"3c4040207c",v:"1c2040201c",w:"3c4030403c",x:"4428102844",y:"9ca0a0907c",z:"4464544c44",
 "{":"0008364100","|":"00007f0000","}":"0041360800","~":"0804081008","—":"0808080808","−":"0808080808"
};

function vfdRows(label,volume,portrait,wrap=true){
 const value=volume ? label+"  "+volume : label;
 if(!wrap)return [value];
 if(!portrait && value.length<=18)return [value];
 if(volume && label.length<=18)return [label,volume];
 if(!volume && label.length<=(portrait?9:18))return [label];
 // Keep each word intact. A long unbroken name scales down instead of clipping.
 let best=[label],score=label.length;
 const spaces=/ +/g;
 let match;
 while((match=spaces.exec(label))!==null){
  const a=label.slice(0,match.index),b=label.slice(match.index+match[0].length);
  if(a && b && Math.max(a.length,b.length)<score){
   best=[a,b];score=Math.max(a.length,b.length);
  }
 }
 if(volume)best.push(volume);
 return best;
}

function drawUnit(ctx,x,y,size){
 ctx.font="600 "+size+"px system-ui,sans-serif";
 ctx.textAlign="left";ctx.textBaseline="middle";
 ctx.fillText("dB",x,y,size*1.55);
}

function drawTextRows(ctx,rows,w,h,font,unit){
 const family=font==="mono"?'"Courier New",monospace':'system-ui,sans-serif';
 const setSize=size=>{ctx.font="600 "+size+"px "+family};
 setSize(100);
 const widths=rows.map(line=>ctx.measureText(line).width);
 const extra=unit?90:0;
 const width=Math.max(1,...widths.slice(0,-1),widths.at(-1)+extra);
 const size=Math.min(w*96/width,h/(rows.length*1.25));
 setSize(size);
 ctx.textAlign="center";ctx.textBaseline="middle";
 rows.forEach((line,i)=>{
  const y=h/2+(i-(rows.length-1)/2)*size*1.25;
  const suffix=unit&&i===rows.length-1;
  ctx.fillText(line,w/2-(suffix?extra*size/200:0),y,w*.96);
  if(suffix)drawUnit(ctx,w/2+(widths[i]-extra)*size/200+size*.12,y+size*.16,size*.48);
 });
}

// Two cell advances, with the same outer margins as two adjacent letters.
// Match the panel's double-D proportions without relying on a system glyph.
function drawDolbyPair(ctx,x,y,pitch,dy=pitch,lean=0,dx=11*pitch/12){
 dolbyPixels((col,row)=>{
  ctx.fillRect(x+(col+.06)*dx+(3-row)*lean,y+(row+.06)*dy,.88*dx,.88*dy);
 });
}

function drawVfd(canvas,label,volume,portrait,{font="matrix",wrap=true,unit="",native=false,fixed=false,receiverStyle=false,text_color="#a4edb3"}={}){
 const width=canvas.clientWidth,h=canvas.clientHeight;
 if(!width||!h)return;
 const d=Math.min(4,window.devicePixelRatio||1);
 canvas.width=Math.round(width*d);canvas.height=Math.round(h*d);
 const ctx=canvas.getContext("2d");
 ctx.scale(canvas.width/width,canvas.height/h);ctx.fillStyle=text_color;
 native=native||label.includes(dolbyPair);
 const rows=vfdRows(label,volume,portrait,wrap&&!native&&!fixed);
 // The diagram has 14 equally spaced 5-column cells. The native FLD
 // includes its own padding; never re-center or trim a captured line.
 fixed=fixed&&rows.length===1&&Array.from(rows[0]).length<=14;
 // The 439-unit canvas includes a 5-unit gutter for the dB annunciator.
 const w=fixed?width*434/439:width;
 const plain=font==="mono"||font==="sans";
 if(plain&&!native&&!fixed)return drawTextRows(ctx,rows,w,h,font,unit);
 const onkyo=receiverStyle&&(font==="matrix"||(!fixed&&font==="round"));
 const height=onkyo?1.27:1,extra=onkyo?3.2:6;
 const widths=rows.map(line=>Array.from(line).length*6-1);
 const wide=Math.max(1,...widths.slice(0,-1),widths.at(-1)+(unit?extra:0));
 const pitch=fixed?w/98:Math.min(w/(wide+(onkyo?1.3:0)),h/((rows.length*10-2)*height));
 const advance=fixed?w/14:6*pitch;
 const dy=fixed?h/8:pitch*height,lean=onkyo?dy*Math.tan(7*Math.PI/180):0;
 rows.forEach((line,row)=>{
  const chars=Array.from(line);
  const suffix=unit&&row===rows.length-1;
  const x0=fixed?(14-chars.length)*advance/2+pitch:Math.max(0,(w-(widths[row]+(suffix?extra:0))*pitch)/2);
  const y0=fixed?dy*.4:Math.max(0,(h-(rows.length*10-2)*dy)/2)+row*10*dy;
  chars.forEach((c,i)=>{
   const pattern=onkyo&&c==="0"?"3e4141413e":vfdFont[c],x=x0+i*advance;
   if(c==="\x12"&&chars[i+1]==="\x13"){
    drawDolbyPair(ctx,x,y0,pitch,dy,lean,fixed?pitch:undefined);
    return;
   }
   if(c==="\x13"&&chars[i-1]==="\x12")return;
   if(c===" ")return;
   if(plain||!pattern){
    // Keep user-defined non-ASCII input glyphs readable instead of replacing them.
    ctx.font=(pitch*6)+"px "+(font==="sans"?"system-ui,sans-serif":"monospace");ctx.textAlign="center";ctx.textBaseline="middle";
    ctx.fillText(c,x+pitch*2.5,y0+dy*3.5,5*pitch);
    return;
   }
   for(let col=0;col<5;col++){
    const mask=parseInt(pattern.slice(col*2,col*2+2),16);
    for(let bit=0;bit<8;bit++)if(mask&(1<<bit)){
     if(onkyo){
      ctx.fillRect(x+(col+.06)*pitch+(3-bit)*lean,y0+(bit+.06)*dy,pitch*.88,dy*.88);
     }else if(font==="round"){
      ctx.beginPath();
      ctx.arc(x+(col+.5)*pitch,y0+(bit+.5)*pitch,pitch*.425,0,Math.PI*2);
      ctx.fill();
     }else if(font==="block"){
      ctx.fillRect(x+col*pitch,y0+bit*pitch,pitch,pitch);
     }else ctx.fillRect(x+(col+.095)*pitch,y0+(bit+.095)*pitch,pitch*.81,pitch*.81);
    }
   }
  });
  if(suffix&&fixed)drawUnit(ctx,w-pitch*.45,y0+6.35*dy,pitch*.95);
  else if(suffix)drawUnit(ctx,x0+(widths[row]+.8)*pitch,y0+5*dy,(onkyo?1.65:3.25)*pitch);
 });
}
