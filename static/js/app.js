const chat = document.getElementById('chat');
const form = document.getElementById('chatForm');
const question = document.getElementById('question');
const trace = document.getElementById('trace');
const sourceUsed = document.getElementById('sourceUsed');
const stopButton = document.getElementById('stopButton');
const exampleButtons = document.querySelectorAll('.example');
let activeController = null;

function escapeHtml(s=''){return s.replace(/[&<>'"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c]));}
function formatText(s=''){return escapeHtml(s).replace(/\n/g,'<br>');}
function safeCitationUrl(value){
  if(typeof value!=='string'||!value) return '';
  try{
    const url=new URL(value,window.location.origin);
    return ['http:','https:'].includes(url.protocol)?url.href:'';
  }catch{return '';}
}
function renderInlineMarkdown(text){
  const codeParts=[];
  const linkParts=[];
  let source=text.replace(/`([^`]+)`/g,(_,code)=>{
    const placeholder=`\u0000C${codeParts.length}\u0000`;
    codeParts.push(`<code>${escapeHtml(code)}</code>`);
    return placeholder;
  });
  source=source.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g,(match,label,url)=>{
    const safeUrl=safeCitationUrl(url);
    if(!safeUrl) return match;
    const placeholder=`\u0000L${linkParts.length}\u0000`;
    linkParts.push(`<a href="${escapeHtml(safeUrl)}" target="_blank" rel="noopener">${escapeHtml(label)}</a>`);
    return placeholder;
  });
  let html=escapeHtml(source)
    .replace(/\*\*(.+?)\*\*/g,'<strong>$1</strong>')
    .replace(/__(.+?)__/g,'<strong>$1</strong>')
    .replace(/(^|[^\w])\*([^*\n]+)\*([^\w]|$)/g,'$1<em>$2</em>$3')
    .replace(/(^|[^\w])_([^_\n]+)_([^\w]|$)/g,'$1<em>$2</em>$3');
  html=html.replace(/\u0000L(\d+)\u0000/g,(_,index)=>linkParts[Number(index)]);
  return html.replace(/\u0000C(\d+)\u0000/g,(_,index)=>codeParts[Number(index)]);
}
function renderMarkdown(markdown){
  const output=[];
  const lines=String(markdown||'').replace(/\r\n?/g,'\n').split('\n');
  let paragraph=[];
  let listType='';
  let codeLines=null;
  const flushParagraph=()=>{
    if(paragraph.length){
      output.push(`<p>${renderInlineMarkdown(paragraph.join('\n')).replace(/\n/g,'<br>')}</p>`);
      paragraph=[];
    }
  };
  const closeList=()=>{
    if(listType){
      output.push(`</${listType}>`);
      listType='';
    }
  };
  for(const line of lines){
    if(/^\s*```/.test(line)){
      flushParagraph();
      closeList();
      if(codeLines===null) codeLines=[];
      else{
        output.push(`<pre><code>${escapeHtml(codeLines.join('\n'))}</code></pre>`);
        codeLines=null;
      }
      continue;
    }
    if(codeLines!==null){
      codeLines.push(line);
      continue;
    }
    if(!line.trim()){
      flushParagraph();
      closeList();
      continue;
    }
    const heading=line.match(/^(#{1,6})\s+(.+)$/);
    if(heading){
      flushParagraph();
      closeList();
      const level=heading[1].length;
      output.push(`<h${level}>${renderInlineMarkdown(heading[2])}</h${level}>`);
      continue;
    }
    if(/^ {0,3}(?:---+|\*\*\*+|___+)\s*$/.test(line)){
      flushParagraph();
      closeList();
      output.push('<hr>');
      continue;
    }
    const quote=line.match(/^>\s?(.*)$/);
    if(quote){
      flushParagraph();
      closeList();
      output.push(`<blockquote><p>${renderInlineMarkdown(quote[1])}</p></blockquote>`);
      continue;
    }
    const item=line.match(/^\s*(?:([-*+])|(\d+)[.)])\s+(.+)$/);
    if(item){
      flushParagraph();
      const nextListType=item[2]?'ol':'ul';
      if(listType!==nextListType){
        closeList();
        listType=nextListType;
        output.push(`<${listType}>`);
      }
      output.push(`<li>${renderInlineMarkdown(item[3])}</li>`);
      continue;
    }
    closeList();
    paragraph.push(line);
  }
  flushParagraph();
  closeList();
  if(codeLines!==null) output.push(`<pre><code>${escapeHtml(codeLines.join('\n'))}</code></pre>`);
  return output.join('');
}
function addMessage(role, text, source='', citations=[]){
  const wrap=document.createElement('div'); wrap.className=`message ${role}`;
  const citeHtml=citations.length?`<div class="citations"><strong>Sources</strong><br>${citations.map(c=>{const url=safeCitationUrl(c.url);return url?`<a href="${escapeHtml(url)}" target="_blank" rel="noopener">${escapeHtml(c.title)}</a>`:escapeHtml(c.title);}).join('<br>')}</div>`:'';
  const formattedText=role==='assistant'?renderMarkdown(text):formatText(text);
  wrap.innerHTML=`<div class="avatar">AI</div><div class="bubble"><div class="markdown-content">${formattedText}</div>${source?`<div class="answer-source">Source: ${escapeHtml(source)}</div>`:''}${citeHtml}</div>`;
  chat.appendChild(wrap); chat.scrollTop=chat.scrollHeight;
  return wrap;
}
function renderTrace(items=[]){trace.innerHTML=items.length?items.map(x=>`<div class="trace-item">${escapeHtml(x)}</div>`).join(''):'<div class="empty">No trace.</div>';}

function createStreamingMessage(){
  const wrap=document.createElement('div');
  wrap.className='message assistant';
  const avatar=document.createElement('div');
  avatar.className='avatar';
  avatar.textContent='AI';
  const bubble=document.createElement('div');
  bubble.className='bubble';
  const answer=document.createElement('div');
  answer.className='markdown-content';
  const status=document.createElement('div');
  status.className='answer-status trace-item';
  status.textContent='Connecting...';
  bubble.append(answer,status);
  wrap.append(avatar,bubble);
  chat.appendChild(wrap);
  chat.scrollTop=chat.scrollHeight;
  return {wrap,bubble,answer,status,rawText:''};
}

function appendAnswerText(message,text){
  message.rawText+=text;
  message.answer.innerHTML=renderMarkdown(message.rawText);
  chat.scrollTop=chat.scrollHeight;
}

function appendAnswerMetadata(bubble,data){
  const source=document.createElement('div');
  source.className='answer-source';
  source.textContent=`Source: ${data.source_used||'unknown'}`;
  bubble.appendChild(source);
  const citations=Array.isArray(data.citations)?data.citations:[];
  if(citations.length){
    const sources=document.createElement('div');
    sources.className='citations';
    const heading=document.createElement('strong');
    heading.textContent='Sources';
    sources.appendChild(heading);
    citations.forEach(citation=>{
      sources.appendChild(document.createElement('br'));
      const url=safeCitationUrl(citation.url);
      if(url){
        const link=document.createElement('a');
        link.href=url;
        link.target='_blank';
        link.rel='noopener';
        link.textContent=citation.title||citation.url;
        sources.appendChild(link);
      }else{
        sources.append(document.createTextNode(citation.title||'Source'));
      }
    });
    bubble.appendChild(sources);
  }
  return citations;
}

function setBusy(busy){
  form.querySelector('button[type="submit"]').disabled=busy;
  question.disabled=busy;
  stopButton.classList.toggle('hidden',!busy);
  exampleButtons.forEach(button=>button.disabled=busy);
}

function processSseLine(line,state,handleEvent){
  if(line===''){
    if(state.data.length){
      handleEvent(state.event,state.data.join('\n'));
    }
    state.event='message';
    state.data=[];
    return;
  }
  if(line.startsWith(':')) return;
  const separator=line.indexOf(':');
  const field=separator<0?line:line.slice(0,separator);
  let value=separator<0?'':line.slice(separator+1);
  if(value.startsWith(' ')) value=value.slice(1);
  if(field==='event') state.event=value;
  if(field==='data') state.data.push(value);
}

function drainSseBuffer(parser,handleEvent,final=false){
  while(true){
    const newline=parser.buffer.search(/[\r\n]/);
    if(newline<0) break;
    if(parser.buffer[newline]==='\r'&&newline===parser.buffer.length-1&&!final) break;
    const width=parser.buffer[newline]==='\r'&&parser.buffer[newline+1]==='\n'?2:1;
    const line=parser.buffer.slice(0,newline);
    parser.buffer=parser.buffer.slice(newline+width);
    processSseLine(line,parser,handleEvent);
  }
  if(final){
    if(parser.buffer){
      processSseLine(parser.buffer,parser,handleEvent);
      parser.buffer='';
    }
    processSseLine('',parser,handleEvent);
  }
}

async function askAgent(q){
  if(activeController) return;
  addMessage('user',q); question.value=''; renderTrace(['Running LangGraph workflow...']); sourceUsed.textContent='Running';
  const controller=new AbortController();
  activeController=controller;
  setBusy(true);
  const message=createStreamingMessage();
  const progress=[];
  let completed=false;
  try{
    const response=await fetch('/api/chat/stream',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:q}),signal:controller.signal});
    if(!response.ok||!response.body) throw new Error('Streaming request failed.');
    const reader=response.body.getReader();
    const decoder=new TextDecoder();
    const parser={buffer:'',event:'message',data:[]};
    const handleEvent=(eventName,rawData)=>{
      let data;
      try{data=JSON.parse(rawData);}catch{throw new Error('The server sent an invalid response.');}
      if(eventName==='token'&&typeof data.text==='string'){
        appendAnswerText(message,data.text);
      }else if(eventName==='status'&&typeof data.message==='string'){
        message.status.textContent=data.message;
        progress.push(data.message);
        renderTrace(progress);
      }else if(eventName==='done'){
        completed=true;
        message.status.remove();
        message.wrap.dataset.rewrittenQuery=data.rewritten_query||q;
        const citations=appendAnswerMetadata(message.bubble,data);
        renderTrace(Array.isArray(data.trace)?data.trace:[]);
        sourceUsed.textContent=data.source_used||'unknown';
        message.wrap.dataset.citations=JSON.stringify(citations);
      }else if(eventName==='error'){
        throw new Error(typeof data.message==='string'?data.message:'Something went wrong while generating the answer.');
      }
    };
    while(true){
      const {value,done}=await reader.read();
      if(done) break;
      parser.buffer+=decoder.decode(value,{stream:true});
      drainSseBuffer(parser,handleEvent);
    }
    parser.buffer+=decoder.decode();
    drainSseBuffer(parser,handleEvent,true);
    if(!completed) throw new Error('The response ended before the answer was complete.');
  }catch(e){
    if(e.name==='AbortError'){
      if(!completed){
        message.status.textContent='Generation stopped.';
        sourceUsed.textContent='Stopped';
      }
    }else{
      controller.abort();
      message.status.textContent=e.message||'Something went wrong while generating the answer.';
      message.status.className='answer-status trace-item';
      renderTrace(['Request failed']);
      sourceUsed.textContent='Error';
    }
  }finally{
    activeController=null;
    setBusy(false);
  }
}
form.addEventListener('submit',e=>{e.preventDefault(); const q=question.value.trim(); if(q) askAgent(q);});
exampleButtons.forEach(b=>b.addEventListener('click',()=>askAgent(b.textContent.trim())));
stopButton.addEventListener('click',()=>activeController?.abort());

const modal=document.getElementById('uploadModal');
document.getElementById('openUpload').onclick=()=>modal.classList.remove('hidden');
document.getElementById('closeUpload').onclick=()=>modal.classList.add('hidden');
document.getElementById('uploadBtn').onclick=async()=>{
  const file=document.getElementById('fileInput').files[0]; const key=document.getElementById('adminKey').value; const status=document.getElementById('uploadStatus');
  if(!file){status.textContent='Choose a file first.'; return;}
  status.textContent='Indexing document...'; const fd=new FormData(); fd.append('file',file);
  try{const r=await fetch('/api/ingest',{method:'POST',headers:{'X-Admin-Key':key},body:fd}); const d=await r.json(); if(!r.ok) throw new Error(d.detail||'Upload failed'); status.textContent=`Indexed ${d.file}: ${d.chunks} chunks.`;}catch(e){status.textContent=`Error: ${e.message}`;}
};