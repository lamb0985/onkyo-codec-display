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

// Measure the actual ink, not the font's em box. Fit each glyph to the
// receiver's five-column character area without shifting the cell centers.
function cellFont(ctx,font,pitch,dy){
 const family=font==="mono"?'"Courier New","Liberation Mono","DejaVu Sans Mono",monospace':font==="sans"?'system-ui,Arial,"Liberation Sans",sans-serif':'"ocd-'+font+'",monospace';
 const weight=font==="mono"||font==="sans"?600:400;
 ctx.font=weight+" 100px "+family;
 ctx.textAlign="center";ctx.textBaseline="alphabetic";
 const cap=ctx.measureText?.("H").actualBoundingBoxAscent||70;
 const size=6.88*dy*100/cap;
 ctx.font=weight+" "+size+"px "+family;
 return (c,x,y)=>{
  const ink=ctx.measureText?.(c),ascent=ink?.actualBoundingBoxAscent||6.88*dy;
  const descent=ink?.actualBoundingBoxDescent||0;
  const width=(ink?.actualBoundingBoxLeft||0)+(ink?.actualBoundingBoxRight||0);
  const maxWidth=4.95*pitch;
  const height=Math.max(1,ascent+descent);
  const fit=Math.min(1,7.88*dy/height);
  const baseline=y+7*dy;
  if(ctx.save&&ctx.restore&&ctx.translate){
   ctx.save();
   ctx.translate(x+2.5*pitch,Math.min(baseline,y+7.88*dy-descent*fit));
   ctx.scale(Math.min(1,maxWidth/(width||1)),fit);
   ctx.fillText(c,0,0);
   ctx.restore();
  }else ctx.fillText(c,x+2.5*pitch,baseline,maxWidth);
 };
}

// Two cell advances, with the same outer margins as two adjacent letters.
// Match the panel's double-D proportions without relying on a system glyph.
function drawDolbyPair(ctx,x,y,pitch,dy=pitch,lean=0,dx=11*pitch/12){
 dolbyPixels((col,row)=>{
  ctx.fillRect(x+(col+.06)*dx+(3-row)*lean,y+(row+.06)*dy,.88*dx,.88*dy);
 });
}

function drawVfd(canvas,label,volume,portrait,{font="matrix",wrap=true,unit="",native=false,fixed=false,receiverStyle=false,show_empty=false,inactive_brightness=0,text_color="#a4edb3"}={}){
 const width=canvas.clientWidth,h=canvas.clientHeight;
 if(!width||!h)return;
 const d=Math.min(4,window.devicePixelRatio||1);
 canvas.width=Math.round(width*d);canvas.height=Math.round(h*d);
 const ctx=canvas.getContext("2d");
 ctx.scale(canvas.width/width,canvas.height/h);ctx.fillStyle=text_color;
 native=native||label.includes(dolbyPair);
 const rows=vfdRows(label,volume,portrait,wrap&&!native&&!fixed);
 // The 439-unit canvas contains 14 cells of 31 units plus a five-unit
 // gutter for dB. Never enlarge a short line or stretch a wrapped row.
 const w=width*434/439;
 const count=Math.max(14,...rows.map(line=>Array.from(line).length));
 const scale=Math.min(w/(31*count),h/(46*rows.length));
 const advance=31*scale,pitch=advance/7,dy=46*scale/8;
 const plain=Object.hasOwn(wirelessFonts,font)&&!["matrix","round","block"].includes(font);
 const letter=plain?cellFont(ctx,font,pitch,show_empty?dy*7/8:dy):null;
 const onkyo=receiverStyle&&(font==="matrix"||(!fixed&&font==="round"));
 const lean=onkyo||show_empty?dy*Math.tan(7*Math.PI/180):0;
 const opacity=Math.max(0,Math.min(100,inactive_brightness))/300;
 rows.forEach((line,row)=>{
  const chars=Array.from(line);
  const suffix=unit&&row===rows.length-1;
  const x0=(w-chars.length*advance)/2+pitch;
  if(show_empty){
   const left=(w-count*advance)/2,top=(h-rows.length*46*scale)/2+row*46*scale;
   const start=Math.floor((count-chars.length)/2);
   for(let i=0;i<count;i++){
    const c=chars[i-start]||" ",x=left+i*advance+pitch,y=top+dy/2;
    const first=c==="\x12"&&chars[i-start+1]==="\x13";
    const second=c==="\x13"&&chars[i-start-1]==="\x12";
    const pattern=first?dolbyCells[0]:second?dolbyCells[1]:onkyo&&c==="0"?"3e4141413e":vfdFont[c];
    if(c!==" "&&!first&&!second&&(plain||!pattern)){
     // Fit the ink in a slanted cell, including fallback fonts and overhangs.
     ctx.save();
     ctx.transform(1,0,-lean/dy,1,x+3.5*lean,y);
     ctx.beginPath();ctx.rect(0,0,5*pitch,7*dy);ctx.clip();
     if(plain)letter(c,0,0);
     else{
      ctx.font=(pitch*6)+"px monospace";ctx.textAlign="center";ctx.textBaseline="middle";
      ctx.fillText(c,2.5*pitch,3.5*dy,5*pitch);
     }
     ctx.restore();
     continue;
    }
    const shift=pattern?.match(/../g).some(col=>parseInt(col,16)&128)?1:0;
    for(let col=0;col<5;col++){
     const mask=pattern?parseInt(pattern.slice(col*2,col*2+2),16)>>shift:0;
     for(let bit=0;bit<7;bit++){
      const lit=!!(mask&(1<<bit));
      if(!lit&&!opacity)continue;
      ctx.globalAlpha=lit?1:opacity;
      const cx=x+(col+.5)*pitch+(3-bit)*lean,cy=y+(bit+.5)*dy;
      if(font==="round"){
       ctx.beginPath();ctx.arc(cx,cy,pitch*.42,0,Math.PI*2);ctx.fill();
      }else{
       const size=font==="block" ? .93 : .80;
       ctx.fillRect(cx-size*pitch/2,cy-size*dy/2,size*pitch,size*dy);
      }
     }
    }
    ctx.globalAlpha=1;
   }
   if(suffix)drawUnit(ctx,left+431*scale,top+41*scale,5*scale);
   return;
  }
  const descender=!plain&&chars.some(c=>vfdFont[c]?.match(/../g).some(col=>parseInt(col,16)&128));
  const y0=(h-rows.length*46*scale)/2+row*46*scale+dy*(descender ? .04 : .4);
  chars.forEach((c,i)=>{
   const pattern=onkyo&&c==="0"?"3e4141413e":vfdFont[c],x=x0+i*advance;
   if(c==="\x12"&&chars[i+1]==="\x13"){
    drawDolbyPair(ctx,x,y0,pitch,dy,lean,pitch);
    return;
   }
   if(c==="\x13"&&chars[i-1]==="\x12")return;
   if(c===" ")return;
   if(plain){letter(c,x,y0);return}
   if(!pattern){
    // Keep user-defined non-ASCII input glyphs readable instead of replacing them.
    ctx.font=(pitch*6)+"px monospace";ctx.textAlign="center";ctx.textBaseline="middle";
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
      ctx.arc(x+(col+.5)*pitch,y0+(bit+.5)*dy,pitch*.425,0,Math.PI*2);
      ctx.fill();
     }else if(font==="block"){
      ctx.fillRect(x+col*pitch,y0+bit*dy,pitch,dy);
     }else ctx.fillRect(x+(col+.095)*pitch,y0+(bit+.095)*dy,pitch*.81,dy*.81);
    }
   }
  });
  if(suffix)drawUnit(ctx,(w+chars.length*advance)/2-pitch*.45,y0+6.35*dy,pitch*.95);
 });
}
