
addEventListener('load',async()=>{
 const consumed=[];
 for(const entry of globalThis.__native_source_font_buffers||[]){
  const raw=Uint8Array.from(atob(entry.data),c=>c.charCodeAt(0));
  if(raw.byteLength!==entry.bytes)throw Error('Source physical font buffer length changed');
  const digestBytes=new Uint8Array(await crypto.subtle.digest('SHA-256',raw));
  const digest=[...digestBytes].map(x=>x.toString(16).padStart(2,'0')).join('');
  if(digest!==entry.sha256)throw Error('Source physical font buffer bytes changed');
  const face=new FontFace(entry.family,raw.buffer,{weight:entry.weight,style:entry.style});
  await face.load();if(face.status!=='loaded')throw Error('Source physical font buffer failed to load');
  document.fonts.add(face);
  consumed.push({family:entry.family,weight:entry.weight,style:entry.style,sha256:digest,bytes:raw.byteLength});
 }
 await document.fonts.ready;
 
 const mathBoxes=()=>{
  const box=n=>{const b=n.getBoundingClientRect();return [b.x,b.y,b.width,b.height]};
  return [...document.querySelectorAll('.math')].map(e=>{
   const math=e.querySelector('mjx-math');
   if(!math)return null;
   const leaves=[...math.querySelectorAll('mjx-c,mjx-line,mjx-surd,mjx-stretchy-h,mjx-stretchy-v')];
   if(leaves.length>10000)throw Error('Source equation exceeds glyph limit');
   return {box:box(math),display:e.classList.contains('display'),font_px:parseFloat(getComputedStyle(e).fontSize),
    glyphs:leaves.map(n=>[n.localName,n.className,getComputedStyle(n,'::before').content,box(n)])};
  });
 };

 const sourceEquations=[...document.querySelectorAll('[data-source-equation]')];
 if(sourceEquations.length){
  await window.MathJax.startup.promise;
  await document.fonts.ready;
  const equationOffsets=[];
  for(const e of sourceEquations){
   const node=e.querySelector('mjx-math');
   if(!node)throw Error('Independent equation failed to typeset');
   const b=node.getBoundingClientRect();
   equationOffsets.push({e,left:Number(e.dataset.left)-b.x,top:Number(e.dataset.top)-b.y});
  }
  // Move every absolute equation before the next geometry read. Mutating a
  // style between bounding-box reads reflows the complete page per equation
  // and exceeds the source-only phase deadline on equation-heavy documents.
  for(const row of equationOffsets){
   row.e.style.left=row.left+'px';
   row.e.style.top=row.top+'px';
  }
 }
 const equationPaint={rows:mathBoxes(),inputs:sourceEquations.length?
    [...window.MathJax.startup.document.math].map(m=>m.math):[],
    errors:document.querySelectorAll('mjx-merror,.MathJax_Error').length};

 const rows=[],nodes=[],records=[];
 for(const e of document.querySelectorAll('[data-source-glyph]')){
  const texts=[];
  const walker=document.createTreeWalker(e,NodeFilter.SHOW_TEXT);
  let current;while((current=walker.nextNode()))texts.push(current);
  if(!texts.length)throw Error('Source glyph span omitted original text');
  const data=texts.map(t=>t.data).join('');
  const locate=(offset,isEnd)=>{
   let at=0;
   for(let i=0;i<texts.length;i++){
    const t=texts[i],next=at+t.data.length;
    if(offset<next)return [t,offset-at];
    if(offset===next&&(i+1<texts.length&&!isEnd))return [texts[i+1],0];
    if(offset===next&&i+1===texts.length)return [t,t.data.length];
    at=next;
   }
   throw Error('Source text offset escaped complete span');
  };
  const range=(start,end)=>{
   const r=document.createRange();
   const [sn,so]=locate(start,false);const [en,eo]=locate(end,true);
   r.setStart(sn,so);r.setEnd(en,eo);return r;
  };
  const target=JSON.parse(e.getAttribute('data-target'));
  let linePrefix=0,leading=0,r;
  if(e.hasAttribute('data-source-line')){
   linePrefix=Number(e.getAttribute('data-source-prefix')||0);
   leading=Number(e.getAttribute('data-source-leading')||0);
   if(!Number.isInteger(linePrefix)||linePrefix<0||linePrefix>64)throw Error('Invalid Source leading context');
   if(!Number.isInteger(leading)||leading<0||leading>4096)throw Error('Invalid Source leading shaping context');
   r=range(linePrefix,linePrefix+1);
   // Target the first visible Source character after hidden leading shaping
   // context and painted prefix spaces.
   if(linePrefix||leading)r=range(leading+linePrefix,leading+linePrefix+1);
  }else r=range(0,data.length);
  const b=r.getBoundingClientRect();
  records.push({e,data,range,target,linePrefix,leading,r,b});
 }
 // Apply every absolute layer offset before reading final metrics. Reading
 // layout after each individual style mutation reflows the whole page once
 // per Source line and exhausts the finite clock on large documents.
 for(const rec of records){
  const {e,target,b}=rec;
  e.style.left=(target[0]-b.x)+'px';e.style.top=(target[1]-b.y)+'px';
 }
 for(const rec of records){
  const {e}=rec;
  const raw=e.getAttribute('data-source-tops');
  if(!raw)continue;
  const tops=JSON.parse(raw);
  if(!Array.isArray(tops)||tops.length>1024)throw Error('Invalid Source inline box tops');
  const current=e.getBoundingClientRect().top;
  const baseline=e.querySelector('i').getBoundingClientRect().y;
  let wanted=current;
  for(const top of tops){
   if(typeof top!=='number'||!Number.isFinite(top))throw Error('Invalid Source inline box top');
   if(top<wanted)wanted=top;
  }
  if(wanted<current){
   const height=baseline-wanted;
   if(!Number.isFinite(height)||height<=0||height>10000)throw Error('Invalid Source line-top strut height');
   e.querySelector('b[data-source-strut]').style.height=height+'px';
   const placed=rec.r.getBoundingClientRect();
   const shift=rec.target[1]-placed.y;
   if(!Number.isFinite(shift)||Math.abs(shift)>10000)throw Error('Invalid Source line-top strut placement');
   e.style.top=(parseFloat(e.style.top)+shift)+'px';
  }
 }
 // Strut layout and fractional pixel parsing can leave a Range box a few
 // layout units off its native target. Converge on the exact source box after
 // every line-box mutation before measuring glyph ink.
 for(const rec of records){
  for(let attempt=0;attempt<3;attempt++){
   const placed=rec.r.getBoundingClientRect();
   const dx=rec.target[0]-placed.x, dy=rec.target[1]-placed.y;
   if(Math.abs(dx)<=1/256&&Math.abs(dy)<=1/256)break;
   if(!Number.isFinite(dx)||!Number.isFinite(dy)||Math.abs(dx)>10000||Math.abs(dy)>10000)
    throw Error('Invalid Source glyph placement correction');
   rec.e.style.left=(parseFloat(rec.e.style.left)+dx)+'px';
   rec.e.style.top=(parseFloat(rec.e.style.top)+dy)+'px';
  }
 }
 for(const rec of records){
  const {e,data,range,target,linePrefix,leading,r}=rec;
  const y=e.querySelector('i').getBoundingClientRect().y;
  const measure=(measureRange,source_id,text)=>{
   const q=measureRange.getBoundingClientRect();
   return {source_id,text,box:[q.x,q.y,q.width,q.height],baseline:[q.x,y]};
  };
  if(e.hasAttribute('data-source-line')){
   const prefix=linePrefix;
   const segments=[];
   let start=leading+prefix;
   for(const [id,size,context] of JSON.parse(e.getAttribute('data-source-line'))){
    const end=start+size, text=data.slice(start,end);
    if(typeof context!=='string'||context.length>2||(context&&!text.endsWith(context)))throw Error('Missing Source kerning context');
    segments.push(measure(range(start,end-context.length),id,text));start=end;
   }
   if(start!==data.length)throw Error('Incomplete Source line');
   rows.push({text:data.slice(leading),segments,prefix});
  }else rows.push(measure(r,e.getAttribute('data-source-glyph'),data));
  nodes.push(e);
 }
 globalThis.__native_glyph_text_nodes=nodes;
 const responsive_images=[...document.querySelectorAll('img[data-native-figure]')].map(e=>{
  const b=e.getBoundingClientRect();
  return {index:Number(e.dataset.nativeFigure),natural:[e.naturalWidth,e.naturalHeight],
   box:[b.x,b.y,b.width,b.height],complete:e.complete};
 });
 const data={ready:document.readyState,width:innerWidth,height:document.documentElement.scrollHeight,
  text:rows,source_font_buffers:consumed,responsive_images,equationPaint};
 const out=document.createElement('pre');out.id='native-browser-observation';out.hidden=true;
 out.textContent=JSON.stringify(data);document.body.append(out);
});
