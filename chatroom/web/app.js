"use strict";
const $ = id => document.getElementById(id);
const appName = document.title;
const icons = {
  plus:"M12 5v14M5 12h14", hash:"M10 3 6 21m12-18-4 18M4 9h17M3 15h17",
  search:"M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0ZM16 16l5 5",
  disk:"M3 6a9 3 0 1 0 18 0 9 3 0 1 0-18 0v12c0 4 18 4 18 0V6M3 12c0 4 18 4 18 0",
  help:"M22 12a10 10 0 1 0-20 0 10 10 0 1 0 20 0ZM9 9a3 3 0 1 1 5 2.2c-1 1-2 1-2 2.8m0 3h.01",
  edit:"m4 16 12-12q1-1 2 0l2 2q1 1 0 2L8 20l-5 1ZM14 6l4 4",
  download:"M12 3v12m-5-5 5 5 5-5M4 15v4q0 2 2 2h12q2 0 2-2v-4",
  panel:"M5 4h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V6q0-2 2-2Zm10 0v16",
  menu:"M3 6h18M3 12h18M3 18h18",x:"m6 6 12 12M6 18 18 6",
  split:"M4 5h4c6 0 3 14 10 14h3m-4-4 4 4-4 4M4 19h4l2-3m4-8 2-3h5m-4-4 4 4-4 4",
  bulb:"M9 18v-2a7 7 0 1 1 6 0v2ZM10 21h4M12 12v6",
  review:"M8 5H5v16h14V5h-3M8 3h8v4H8Zm1 10 2 2 4-4",
  at:"M16 12a4 4 0 1 0-8 0 4 4 0 1 0 8 0V8v5c0 5 6 3 6-1a10 10 0 1 0-4 8",
  down:"m6 9 6 6 6-6",send:"m21 3-7 18-4-8-8-4ZM10 13 21 3",
  paperclip:"M20 11 11 20a6 6 0 0 1-8-8l9-9a4.25 4.25 0 0 1 6 6l-9 9a2.12 2.12 0 0 1-3-3l8-8",
  bubble:"M21 12a9 9 0 0 1-13 8l-5 1 1-5a9 9 0 1 1 17-4ZM8 12h.1m4 0h.1m4 0h.1",
  layers:"m2 8 10-5 10 5-10 5ZM2 12l10 5 10-5M2 16l10 5 10-5",
  lock:"M6 10h12q2 0 2 2v8H4v-8q0-2 2-2Zm2 0V7a4 4 0 1 1 8 0v3m-4 4v2",
  reply:"M9 5 2 12l7 7v-4q9 0 13 5-1-11-13-11Z",
  copy:"M9 9h12v12H9ZM15 5V3H3v12h2",
  stop:"M5 5h14v14H5Z"
};
function svg(path) {
  return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+path+'"/></svg>';
}
function el(tag, cls, text) {
  const n=document.createElement(tag);
  if(cls)n.className=cls;
  if(text!==undefined)n.textContent=text;
  return n;
}
function icon(name) {
  const i=el("i");i.innerHTML=svg(icons[name]);return i;
}
document.querySelectorAll("[data-icon]").forEach(n=>n.replaceWith(icon(n.dataset.icon)));
function avatar(name) {
  const e=el("div","avatar "+(["我","报告"].includes(name)?"me":name));
  if(name==="GPT"){
    const petals=Array.from({length:6},(_,i)=>'<path transform="rotate('+i*60+' 12 12)" d="M12 8.2 17.5 11.4v4.5a5.5 5.5 0 0 1-10.3 2.7"/>').join("");
    e.innerHTML='<svg viewBox="-1 -1 26 26" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linejoin="round">'+petals+'</svg>';
  }else if(name==="Gemini"){
    const gradient="gem"+(++avatarSerial);
    e.innerHTML='<svg viewBox="0 0 24 24"><defs><linearGradient id="'+gradient+'" x2=".75" y2=".95"><stop stop-color="#ee7390"/><stop offset=".48" stop-color="#7763ed"/><stop offset="1" stop-color="#3099ff"/></linearGradient></defs><path fill="url(#'+gradient+')" d="M12 0Q13 11 24 12Q13 13 12 24Q11 13 0 12Q11 11 12 0"/></svg>';
  }else if(name==="Claude"){
    e.innerHTML=svg("M2 12h20M12 2v20M3.3 7l17.4 10M7 3.3l10 17.4M3.3 17 20.7 7M7 20.7 17 3.3");
  }else if(name==="报告")e.append(icon("review"));
  else e.textContent=name.slice(0,1);
  return e;
}
let avatarSerial=0;
let token=location.hash.slice(1)||sessionStorage.getItem("room-token");
sessionStorage.setItem("room-token",token);
history.replaceState(null,"",location.pathname);
let state=null, active=null, version=null, reading=false, sequence=0, toastTimer;
const drafts=new Map();
const targetText=el("span");
$("target").before(targetText);
function draft(){
  if(!drafts.has(active))drafts.set(active,{mode:"chat",limit:3,target:"all",text:"",reply:null,file:null,busy:false});
  return drafts.get(active);
}
function toast(text){
  $("toast").textContent=text;$("toast").hidden=false;
  clearTimeout(toastTimer);toastTimer=setTimeout(()=>$("toast").hidden=true,3500);
}
async function api(path,data){
  const opts={headers:{"X-Room-Token":token}};
  if(data){opts.method="POST";opts.body=JSON.stringify(data);opts.headers["Content-Type"]="application/json";}
  const response=await fetch("/api/"+path,opts);
  const body=await response.json();
  if(!response.ok)throw new Error(body.error||"本地连接失败");
  return body;
}
async function refresh(rid=active,force=false){
  if(reading&&!force)return;
  const ticket=++sequence;reading=true;
  const params=new URLSearchParams();
  if(rid)params.set("rid",rid);
  if(!force&&version!==null)params.set("since",version);
  try{
    const data=await api("state?"+params);
    if(ticket!==sequence)return;
    $("connected").textContent="本地存储";
    if(!data.rooms)return;
    const change=active!==data.rid;
    state=data;active=data.rid;version=data.version;
    const title=data.rooms.find(r=>r.id===active).name;
    $("title").textContent=title;document.title=title+" · "+appName;
    rooms();members();timeline(change);controls(change);renderCards();
  }catch(e){
    if(ticket===sequence){
      $("connected").textContent="连接已断开";
      if(force||!state)toast(e.message==="Failed to fetch"?"连接失败，请重新启动聊天室":e.message);
    }
  }finally{if(ticket===sequence)reading=false;}
}
function rooms(){
  const nav=$("rooms");nav.replaceChildren();$("count").textContent=state.rooms.length;
  for(const r of state.rooms){
    if(!r.name.toLowerCase().includes($("filter").value.trim().toLowerCase()))continue;
    const b=el("button",r.id===active?"selected":"");b.title=r.name;
    b.append(icon("hash"),el("span","",r.name));
    if(r.active||r.count)b.append(el("small",r.active?"pulse":"",r.active?"":r.count));
    b.onclick=()=>{closePanels();refresh(r.id,true);};
    nav.append(b);
  }
  if(!nav.childElementCount)nav.append(el("p","","没有匹配的房间"));
}
function members(){
  const list=$("members");list.replaceChildren();
  const picker=$("target");picker.length=1;
  let n=1;
  for(const a of [{name:"我",label:"主持人",status:"self"},...state.agents]){
    const p=el("div","person "+a.status);
    const info=el("div");info.append(el("strong","",a.name));
    if(a.status==="ready"){
      picker.add(new Option(a.name,a.name));n++;
      p.title=a.label+" · "+a.model;
    }
    let controlsWrap=null;
    if(a.options&&a.options.length){
      const wrap=el("div","model-controls");
      const modelSelect=el("select","model-select");
      modelSelect.setAttribute("aria-label",a.name+" 模型");
      for(const opt of a.options)modelSelect.add(new Option(opt.label||opt.id,opt.id));
      modelSelect.value=a.model_id;
      modelSelect.disabled=!!state.job;
      wrap.append(modelSelect);
      const cur=a.options.find(o=>o.id===a.model_id);
      let effortSelect=null;
      if(cur?.efforts?.length){
        effortSelect=el("select","effort-select");
        effortSelect.setAttribute("aria-label",a.name+" 推理强度");
        for(const lv of cur.efforts)effortSelect.add(new Option(lv,lv));
        effortSelect.value=a.effort;
        effortSelect.disabled=!!state.job;
        wrap.append(effortSelect);
      }
      const onChange=async()=>{
        modelSelect.disabled=true;
        if(effortSelect)effortSelect.disabled=true;
        try{
          const {result}=await api("model",{name:a.name,model:modelSelect.value,effort:effortSelect?effortSelect.value:""});
          await refresh(active,true);
          toast(a.name+" 已切换为 "+result.model);
        }catch(e){
          toast(e.message);
          await refresh(active,true);
        }
      };
      modelSelect.onchange=onChange;
      if(effortSelect)effortSelect.onchange=onChange;
      controlsWrap=wrap;
    }else if(a.status!=="reserved")info.append(el("small","",a.model||a.label));
    p.append(avatar(a.name),info);
    if(["ready","self"].includes(a.status)){
      const dot=el("span","dot");dot.title=a.status==="self"?"本机":"已检测到 "+a.label+" CLI";p.append(dot);
    }else p.append(el("span","status",a.status==="reserved"?"待接入":"未检测到"));
    if(controlsWrap)p.append(controlsWrap);
    list.append(p);
  }
  $("num").textContent=n;
  $("desktop").lastChild.textContent=Object.keys(state.bindings).length?"管理桌面会话":"绑定桌面会话";
  $("desktop").disabled=!!state.job;
}
function action(title,key,handler){
  const button=el("button");button.title=title;button.setAttribute("aria-label",title);
  button.append(icon(key));button.onclick=handler;return button;
}
function message(m,byId){
  const a=el("article");a.id="m"+m.id;
  if(m.author==="系统"){a.className="system";a.textContent=m.body;return a;}
  const content=el("div","entry"),head=el("div","message-head");
  const stamp=el("time","",m.stamp.slice(11,16));stamp.title=m.stamp.replace("T"," ");
  head.append(el("strong","",m.author),el("small","",m.tag),stamp);
  if(m.seconds!=null)head.append(el("time","",m.seconds+" s"));
  head.append(el("div","spacer"),action("引用回复","reply",()=>{
    draft().reply=m.id;draft().challenge=false;controls();$("input").focus();
  }),action("复制","copy",async()=>{
    try{await navigator.clipboard.writeText(m.body);toast("已复制");}catch{toast("无法访问剪贴板，请选择文本复制");}
  }));
  if(state.agents.some(a=>a.name===m.author)){
    const challenge=el("button","challenge","质疑");
    challenge.onclick=()=>challengeMessage(m);
    head.append(challenge);
  }
  content.append(head);
  const parent=byId.get(m.reply);
  if(parent&&(m.author==="我"||parent.author!=="我")){
    const link=el("button","reply",parent.author+"　"+parent.body.slice(0,100));
    link.onclick=()=>{const node=$("m"+m.reply);node.scrollIntoView({block:"center",behavior:"smooth"});node.classList.remove("flash");void node.offsetWidth;node.classList.add("flash");};
    content.append(link);
  }
  const text=el("div","text");
  if(m.author==="我"){text.classList.add("plain");text.textContent=m.body;}
  else {
    try{
      text.append(DOMPurify.sanitize(marked.parse(m.body,{breaks:true}),{
        ALLOWED_TAGS:"p br em strong del h1 h2 h3 h4 h5 h6 blockquote ul ol li hr pre code table thead tbody tr th td".split(" "),
        ALLOWED_ATTR:[],ALLOW_DATA_ATTR:false,RETURN_DOM_FRAGMENT:true
      }));
    }catch{text.textContent=m.body;}
  }
  content.append(text);a.append(avatar(m.author),content);return a;
}
function timeline(change){
  const feed=$("feed"),list=$("messages"),rows=state.messages;
  const follow=change||feed.scrollHeight-feed.scrollTop-feed.clientHeight<100;
  $("welcome").hidden=!!rows.length;
  if(change)list.replaceChildren();
  const byId=new Map(rows.map(m=>[m.id,m]));
  for(const m of rows.slice(list.childElementCount))list.append(message(m,byId));
  if(follow)feed.scrollTop=feed.scrollHeight;
}
function controls(change=false){
  const d=draft(),job=state.job;
  if(change)$("input").value=d.text;
  $("target").value=d.target;
  $("target").disabled=d.mode==="round"||!!d.challenge;
  for(const b of document.querySelectorAll("[data-mode]"))b.disabled=!!d.challenge;
  targetText.textContent=$("target").selectedOptions[0]?.text||"未接入";
  for(const b of document.querySelectorAll("[data-mode]"))b.setAttribute("aria-pressed",b.dataset.mode===d.mode);
  for(const b of $("rounds").children)b.setAttribute("aria-pressed",+b.textContent===d.limit);
  $("rule").textContent=d.mode==="round"?(d.limit===1?"只做独立判断，不交叉审查。":"双方明确同意同一提案时提前结束。"):"仅被邀请的成员可互相点名。";
  const parent=state.messages.find(m=>m.id===d.reply);
  $("quote").hidden=!parent;
  if(parent)$("quote").firstChild.textContent=(d.challenge?"定向质疑 · ":"")+parent.author+"　"+parent.body.slice(0,120);
  $("attachment").hidden=!d.file;
  if(d.file)$("attachment").firstChild.textContent=d.file.name+" · "+d.file.text.length+" 字符";
  $("activity").hidden=!job;
  if(job){
    $("progress").textContent=job.stopping?"正在停止…":job.queued?"本轮结束后将回应插话":job.pending.length?"第 "+job.n+"/"+job.limit+" 轮 · "+job.pending.join("、")+" 正在思考…":"正在整理…";
    $("stop").disabled=job.stopping;
  }
  $("send").firstChild.textContent=job?"插话":"发送";
  $("hint").textContent=job?"插话将在本轮结束后替代后续轮次":"Enter 发送 · Shift + Enter 换行";
  $("send").disabled=d.busy||!!job?.stopping||!!job?.queued||!d.text.trim();
}
async function submit(){
  if(!state||$("send").disabled)return;
  const d=draft(),rid=active,original=d.text;
  const body=original.trim()+(d.file?"\n\n--- 附件 · "+d.file.name+" ---\n"+d.file.text:"");
  d.busy=true;controls();
  try{
    const sessions=Object.fromEntries(Object.entries(state.bindings).map(([name,v])=>[name,v.id]));
    await api("send",{rid,body,mode:d.mode,target:d.target,limit:d.limit,reply:d.reply,sessions,challenge:!!d.challenge});
    if(d.text===original){d.text="";d.reply=null;d.file=null;if(d.challenge)d.target="all";d.challenge=false;}
    if(active===rid){
      $("input").value=d.text;
      await refresh(rid,true);
      $("feed").scrollTop=$("feed").scrollHeight;
      $("input").focus();
    }
  }catch(e){toast(e.message);}
  finally{d.busy=false;controls();}
}
$("input").oninput=()=>{draft().text=$("input").value;if(state)controls();};
$("input").onkeydown=e=>{
  if(e.key==="Enter"&&!e.shiftKey&&!e.isComposing&&e.keyCode!==229){e.preventDefault();submit();}
};
$("send").onclick=submit;
$("stop").onclick=async()=>{try{await api("stop",{rid:active});await refresh(active,true);}catch(e){toast(e.message);}};
$("target").onchange=()=>{draft().target=$("target").value;controls();};
$("quote").lastChild.onclick=()=>{const d=draft();d.reply=null;if(d.challenge)d.target="all";d.challenge=false;controls();};
$("attachment").lastChild.onclick=()=>{draft().file=null;controls();};
$("attach").onclick=()=>$("file").click();
$("file").onchange=async()=>{
  const file=$("file").files[0],d=draft();$("file").value="";
  if(!file)return;
  if(!/\.(txt|md)$/i.test(file.name)||file.size>50000)return toast("请选择 50 KB 以内的 TXT 或 Markdown 文件");
  try{
    const text=new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer());
    if(text.length>12000||!text.trim())return toast("附件为空或超过 12000 字符");
    d.file={text,name:file.name};controls();
  }catch{toast("无法读取，请使用 UTF-8 文本");}
};
for(const b of document.querySelectorAll("[data-mode]"))b.onclick=()=>{
  draft().mode=b.dataset.mode;if(draft().mode==="round")draft().target="all";controls();
};
for(const b of $("rounds").children)b.onclick=()=>{draft().limit=+b.textContent;controls();};
const examples={
  "比较方案":["round","请分别比较两个方案的收益、风险和适用条件，再互相检查结论。\n方案 A：\n方案 B："],
  "头脑风暴":["chat","请各自提出三个不同的思路，并挑一个值得尝试的方向。我的问题是："],
  "交叉评审":["round","请先独立检查以下内容，再交叉审查对方的依据，列出仍有分歧的地方。\n"]
};
for(const b of document.querySelectorAll("[data-template]"))b.onclick=()=>{
  const [mode,text]=examples[b.dataset.template],d=draft();
  if(!d.text.startsWith(text))d.text=text+d.text;
  d.mode=mode;d.target="all";controls(true);$("input").focus();
};
$("filter").oninput=()=>{if(state)rooms();};
function openForm(rename){
  closePanels();const dlg=$("roomDialog");dlg.querySelector("h2").textContent=rename?"重命名房间":"新建房间";
  $("name").value=rename?$("title").textContent:"";dlg.showModal();$("name").select();
  $("roomForm").onsubmit=async e=>{
    e.preventDefault();if(!$("name").value.trim())return;
    try{
      const {result}=await api("room",{name:$("name").value,rid:rename?active:null});
      dlg.close();$("filter").value="";await refresh(result,true);$("input").focus();
    }catch(e){dlg.close();toast(e.message);}
  };
}
$("create").onclick=()=>openForm(false);$("rename").onclick=()=>openForm(true);
$("help").onclick=()=>$("guide").showModal();
for(const b of document.querySelectorAll("[data-close]"))b.onclick=()=>b.closest("dialog").close();
$("export").onclick=()=>{
  if(!state?.messages.length)return toast("房间里还没有消息");
  const title=$("title").textContent;
  const lines=state.messages.map(m=>"## #"+m.id+" "+m.author+" · "+m.stamp.replace("T"," ")+" "+m.tag+
    (m.reply?" · 回复 #"+m.reply:"")+"\n\n"+m.body);
  if(state.issues.length)lines.push("## 议题与分歧\n\n"+state.issues.map(q=>"#"+q.qid+" "+q.asker+" → "+q.target+" · "+q.status+" · 原文 #"+q.source+(q.response?" · 回应 #"+q.response:"")+(q.decision?" · 表态 #"+q.decision:"")).join("\n\n"));
  const link=el("a");link.download=title.replace(/[\\/:*?"<>|]/g,"_")+"-讨论记录.md";
  link.href=URL.createObjectURL(new Blob(["# "+title+"\n\n"+lines.join("\n\n")+"\n"],{type:"text/markdown;charset=utf-8"}));
  link.click();setTimeout(()=>URL.revokeObjectURL(link.href),5000);
};
function closePanels(){document.body.classList.remove("show-left","show-right");$("shade").hidden=true;}
$("panel").onclick=()=>{
  if(innerWidth<=1050){document.body.classList.add("show-right");$("shade").hidden=false;}
  else document.body.classList.toggle("hide-right");
};
$("menu").onclick=()=>{document.body.classList.add("show-left");$("shade").hidden=false;};
$("closePanel").onclick=$("shade").onclick=closePanels;
window.onresize=()=>{closePanels();document.body.classList.remove("hide-right");};
document.addEventListener("keydown",e=>{if(e.key==="Escape")closePanels();});
function challengeMessage(m){
  Object.assign(draft(),{reply:m.id,target:m.author,mode:"chat",challenge:true});
  controls();$("input").focus();
}
function renderCards(){
  const cards=$("cards"),rows=new Map(state.messages.map(m=>[m.id,m]));
  $("openCount").textContent=state.issues.filter(q=>["待回应","待确认","保留分歧"].includes(q.status)).length;
  cards.replaceChildren();
  if(!state.issues.length)cards.append(el("p","empty","暂无议题。点击一条成员发言旁的「质疑」，输入具体问题后发送。"));
  for(const q of state.issues){
    const card=el("section","issue");
    card.append(el("strong","",q.asker+" → "+q.target+" · "+q.status));
    const ids=new Set([q.source,q.qid,q.latest,q.response,q.decision].filter(Boolean));
    for(const id of [...ids].sort((a,b)=>a-b)){
      const m=rows.get(id);if(!m)continue;
      const link=el("button","evidence","#"+id+" "+m.author+"　"+(id===q.source&&q.quote?q.quote:m.body));
      link.onclick=()=>{$("issueList").close();const node=$("m"+id);node.scrollIntoView({block:"center"});node.classList.add("flash");};
      card.append(link);
    }
    const actions=el("div","actions");
    const add=(label,fn)=>{const b=el("button","",label);b.onclick=fn;actions.append(b);};
    const live=["待回应","待确认"].includes(q.status);
    const options=live?{keep:"保留分歧",close:"结束"}:{reopen:"重新开启"};
    if(q.response)options.accept="采纳回应";
    options.reject="采纳质疑";
    for(const [action,label] of Object.entries(options))add(label,async()=>{
      try{await api("decision",{rid:active,qid:q.qid,action});await refresh(active,true);}
      catch(e){$("issueList").close();toast(e.message);}
    });
    add("继续追问",()=>{$("issueList").close();challengeMessage(rows.get(q.response||q.source));});
    card.append(actions);cards.append(card);
  }
}
$("board").onclick=()=>$("issueList").showModal();
const selects={GPT:$("codexSession"),Gemini:$("geminiSession")};
let loading=0;
async function loadSessions(){
  const ticket=++loading;
  $("sessionNotice").textContent="正在查找桌面会话…";$("saveSessions").disabled=true;
  try{
    const {result}=await api("sessions",{});
    if(ticket!==loading)return;
    for(const [name,select] of Object.entries(selects)){
      select.replaceChildren(new Option("独立 CLI · 不绑定",""));
      for(const x of result[name])select.add(new Option(x.title+" · "+x.id.slice(-8),x.id));
      const old=state.bindings[name];
      if(old&&!result[name].some(x=>x.id===old.id))select.add(new Option("当前不可见 · "+old.title,old.id));
      select.value=old?.id||"";
    }
    $("sessionNotice").textContent=result.notice||(!result.Gemini.length?"未检测到可绑定的 Antigravity 对话，请打开已有对话后刷新。":"选择独立 CLI 并保存即可解绑。");
    $("saveSessions").disabled=false;
  }catch(e){$("sessionNotice").textContent=e.message;}
}
$("desktop").onclick=()=>{$("sessions").showModal();loadSessions();};
$("reloadSessions").onclick=loadSessions;
$("saveSessions").onclick=async()=>{
  const selected={};
  for(const [name,s] of Object.entries(selects))if(s.value)selected[name]=s.value;
  $("saveSessions").disabled=true;
  try{await api("bind",{rid:active,selected});$("sessions").close();await refresh(active,true);toast("已保存本房间的会话选择");}
  catch(e){$("sessionNotice").textContent=e.message;}
  finally{$("saveSessions").disabled=false;}
};
refresh(null,true);
setInterval(()=>refresh(),1100);
