"use strict";
const $=id=>document.getElementById(id);
const key=location.hash.slice(1);
let state, busy=false, choice='mid', tab='log', timer, toastTimer, pending='';
let composing=false, paused=false, checking=false, speakTimer;
const hybrid=()=>state.online&&state.game.mode!=='ai';
const typing=()=>composing||!!$('line').value.trim();
let released=false,lastDraft='',stamp=0;
const writing=()=>!released&&(paused||typing());
const holding=()=>state?.online&&state.game?.turn===1&&writing()&&!state.retry;
// Only a renewable yes/no signal leaves the browser. No text until Send.
function signalDraft(force=false){
  const h=state?.game;
  if(!h)return;
  const on=!!(state.online&&!h.result&&writing()&&!document.hidden);
  const key=on?h.num+':'+state.seq:'';
  if(key===lastDraft&&!(force&&on))return;
  lastDraft=key;
  stamp=Math.max(stamp+1,Date.now());
  api('draft',{hand:h.num,writing:on,stamp}).catch(()=>{});
}
setInterval(()=>{if(lastDraft)signalDraft(true)},1600);
let lastSizing=-Infinity;
function signalSizing(){
  const h=state?.game,now=performance.now();
  if(h?.turn!==0||state.beat!=='heard'||now-lastSizing<220||document.hidden)return;
  lastSizing=now;
  api('sizing',{hand:h.num}).catch(()=>{});
}
function listen(){
  paused=true;released=false;clearTimeout(timer);
  signalDraft();controls();chatControls();$('line').focus();
}
function goFirst(){
  released=true;paused=false;signalDraft();
  controls();chatControls();
  if(!state.busy&&(!state.waitingReply||hybrid()&&!state.keyPending))send(state.game.mode==='ai'?'personal_move':'bot',{early:true});
  else schedule();
}
const number=x=>x.toLocaleString('en-US');
const names={easy:'新手',mid:'熟手',hard:'高手',ai:'模型'};
const modelName=()=>state.model||'本地对局';
function toast(s){
  $('error').textContent=s;$('error').hidden=false;
  clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('error').hidden=true,6500);
}
async function api(cmd,args={}){
  const res=await fetch('/table',{method:'POST',headers:{'X-Seat':key,'Content-Type':'application/json'},
    body:JSON.stringify({cmd,seq:state?.seq,...args})});
  const data=await res.json();
  if(!res.ok)throw new Error(data.error||'请从本地入口重新开桌');
  return data;
}
function put(parent,kind,txt,cls=''){
  const el=document.createElement(kind);el.textContent=txt;el.className=cls;parent.append(el);return el;
}
function button(id,txt,fn,cls=''){
  const el=put($('actions'),'button',txt,cls);el.id=id;el.onclick=fn;return el;
}
const suit={s:'♠',h:'♥',d:'♦',c:'♣'};
const cardName=c=>(c[0]==='T'?'10':c[0])+suit[c[1]];
function cards(el,list,slots,hidden=false){
  el.replaceChildren();
  for(let i=0;i<slots;i++){
    const c=list[i];
    if(c){
      const piece=put(el,'div',c[0]==='T'?'10':c[0],'card'+('hd'.includes(c[1])?' red':''));
      put(piece,'i',({s:'♠',h:'♥',d:'♦',c:'♣'})[c[1]]);
    }else if(hidden)put(put(el,'div','','card back'),'b','✦');
    else put(el,'div','✧','card empty');
  }
}
function feed(){
  if(!state?.game)return;
  const f=$('feed'), h=state.game;
  if(tab==='talk')$('tableTalk').hidden=true;
  const keepPlace=tab==='talk'&&f.dataset.tab===tab&&!pending&&f.scrollHeight-f.scrollTop-f.clientHeight>24;
  const oldTop=f.scrollTop;
  f.dataset.tab=tab;
  f.replaceChildren();
  $('logTab').className=tab==='log'?'active':'';
  $('talkTab').className=tab==='talk'?'active':'';
  $('talkbox').hidden=!state.online;
  $('invite').hidden=state.online||tab!=='talk';
  $('inviteBtn').textContent=state.model?'开启桌边聊天':'配置模型接口';
  chatControls();
  if(tab==='log'){
    function flips(n){
      return state.showLog?.[n]||[];
    }
    state.past.slice(0,h.result?-1:undefined).forEach(s=>{
      const d=put(f,'details','');
      const rows=s.split('；');
      put(d,'summary',s.split('：')[0]+'　'+rows.at(-1));
      rows.forEach(line=>put(d,'div',line,'event'));
      flips(Number(s.match(/\d+/)?.[0])).forEach(line=>put(d,'div',line,'event'));
    });
    put(f,'small','第 '+h.num+' 手　/　'+h.street);
    h.history.forEach(line=>put(f,'div',line,'event'));
    flips(h.num).forEach(line=>put(f,'div',line,'event'));
  }else{
    const replies=Math.max(0,state.jobs-(state.automatic&&!state.spoken?1:0));
    if(!state.chat.length&&!pending&&!replies)put(f,'p',!state.online?(state.model?'打开桌边聊天，即可给对手发消息。':'当前是本地对局。\n配置模型接口后可以和对手聊天。'):
      h.mode==='ai'?'对手的每个决定由模型完成。\n你发出的消息也会影响打法。':
      state.initiative?'本地算法出牌，关键牌由模型决定。':'对手使用本地算法。发消息时，模型也可参与当前决定。','welcome');
    for(const [i,[n,who,line]] of state.chat.entries()){
      const ref=state.refs?.[i];
      const delayed=state.refs?ref?.late:n!==h.num&&who==='对手';
      put(f,'small',who+'　·　'+(delayed?'回第 ':'第 ')+n+' 手'+(ref?.street?' · 回'+ref.street:''),who==='玩家'?'mine':'');
      const bubble=put(f,'div','','bubble');
      if(ref){
        const quote=put(bubble,'span','你说：'+ref.quote,'replyQuote');
        quote.title=ref.quote;
      }
      bubble.append(document.createTextNode(line));
      if(state.reveals?.[i]){
        const strip=put(bubble,'div','亮牌','turnedUp');
        for(const c of state.reveals[i])put(strip,'b',cardName(c),'hd'.includes(c[1])?'red':'');
      }
    }
    if(pending){put(f,'small','玩家','mine');put(f,'div',pending,'bubble')}
    if(state.failure)put(f,'div',state.failure,'failure');
    if(pending||replies){
      const note=replies?(state.beat==='heard'?'已收到':'正在回复'):'正在发送';
      put(f,'small',note+(replies>1?' · '+replies+' 条':'')+'…','pulse');
    }
  }
  if(keepPlace){f.scrollTop=oldTop;return}
  f.scrollTop=f.scrollHeight;
  // For a longer reply, start at the first line rather than hiding it above the fold.
  const tail=f.lastElementChild;
  if(tail?.classList.contains('bubble')&&tail.offsetHeight>f.clientHeight-38)
    f.scrollTop=Math.max(0,tail.offsetTop-30);
}
function chatControls(){
  const h=state.game;
  const personal=h.mode==='ai',level=names[state.baseMode||h.mode];
  $('opponentMode').hidden=!state.baseMode;
  $('level').textContent=personal?'模型局':level+'局';
  $('opponentMode').title=personal?'牌桌设置 · 每步 1 次请求，随时可拨回'+level+'档':'牌桌设置 · 当前难度：'+level;
  $('opponentMode').setAttribute('aria-label',$('level').textContent+'，打开牌桌设置');
  $('apiSummary').textContent=state.model||'未配置 · 可选';
  $('apiOpen').title=state.endpoint||'自填 API 以启用模型出牌和桌边聊天';
  $('onlineNow').hidden=!state.model||personal;
  $('onlineNow').setAttribute('aria-pressed',String(state.online));
  $('personal').hidden=!state.model;
  $('personal').setAttribute('aria-checked',String(personal));
  $('personal').title=personal?'拨回'+level+'，不重新发牌。已发出的请求可能仍会计费。':'轮到对手自动调用，每个决定 1 次请求。';
  $('personalFee').textContent=personal?'关闭回到'+level+'档':'每步 1 次';
  $('initiative').hidden=!state.online||personal;
  $('react').hidden=!state.online;
  $('react').setAttribute('aria-pressed',String(state.react));
  $('banter').hidden=!state.online;
  $('banter').setAttribute('aria-pressed',String(state.online&&state.banter));
  $('banterCount').textContent=personal?'随出牌，不另调用':state.banterUsed?'本手已用':'每手最多 1 次';
  $('initiative').setAttribute('aria-pressed',String(state.initiative));
  $('allowance').textContent=state.keyUsed?'本手已用':'每手最多 1 次';
  $('hint').textContent=state.beat==='heard'?'已收到 · 可以继续出牌':personal?'每步 1 次 · 连发可合并':'连发可合并 · 回车发送';
  $('hint').title=modelName()+'　/　回车发送，Shift + 回车换行';
  $('mode').title=state.online?modelName():'';
  $('mode').textContent=personal?modelName():
    !state.online?'本地对局':state.busy?'模型思考中':state.initiative?'模型参与关键牌':'可聊天';
  $('title').textContent=personal?'模型':level;
}
// Pace is based only on public events, never on cards, hand strength or the chosen action.
function thinkTime(){
  if(state.game.mode==='ai')return 690;
  if(state.keyPending)return 480; // start the real decision without another artificial pause
  const h=state.game, due=Math.max(0,h.bets[0]-h.bets[1]);
  const reading=h.board.length&&h.bets.every(v=>v===0);
  const look=reading?(h.board.length===3?730:440):due>=40?780:due>5?360:0;
  const beat=(Math.random()+Math.random())*470;
  const hesitation=Math.random()<.2?470+Math.random()*540:0;
  return Math.round(920+look+beat+hesitation);
}
function canPlay(){
  return state?.game?.turn===1&&(state.game.mode!=='ai'||state.baseMode&&state.jobs<4)&&!document.hidden&&
    !busy&&!state.busy&&!state.waitingReply&&!state.retry&&!document.querySelector('dialog[open]')&&
    !holding();
}
function canSpeak(){
  return state?.canSpeak&&!busy&&!document.hidden&&!writing()&&!document.querySelector('dialog[open]');
}
function schedule(){
  clearTimeout(timer);clearTimeout(speakTimer);
  if(canPlay())timer=setTimeout(()=>{if(canPlay())send(state.game.mode==='ai'?'personal_move':'bot')},thinkTime());
  if(canSpeak())speakTimer=setTimeout(async()=>{
    if(!canSpeak())return;
    try{
      const next=await api('speak');
      if(!busy&&next.seq===state.seq&&next.revision>state.revision)applyState(next);
    }catch{/* A newer play takes priority over a passing remark. */}
  },2100+Math.random()*2600);
}
document.addEventListener('visibilitychange',()=>{signalDraft();schedule()});
function composingChanged(){
  if(!state?.game||!state.online)return;
  released=false;paused=false;
  // A visible, unsent draft keeps renewing the hold, even between keystrokes.
  signalDraft();
  if(state.game.turn===1&&Boolean($('resume')?.dataset.draft)!==Boolean(holding()))controls();
  chatControls();schedule();
}
function talk(move){
  if(busy||composing||!state?.game||move&&state.busy)return;
  const field=$('line'),line=field.value.trim();
  if(!move&&!line){field.focus();return}
  field.value='';
  // The reply command releases the hold atomically with replacing the move.
  lastDraft='';released=false;
  tab='talk';pending=line;paused=false;
  feed();
  field.focus({preventScroll:true});
  send(move?'move':'reply',{line});
}
// Only the confirmed positions go to the dealer. A selection stays on this page.
let revealChoice=0;
function updatePockets(){
  const h=state.game;
  document.querySelectorAll('#me .cards .card').forEach((node,i)=>{
    const name=cardName(h.holes[0][i]);
    const shown=!!state.shown?.[i];
    const selectable=!!(h.result&&!h.show&&state.shown&&!shown);
    const chosen=!!(revealChoice&(1<<i));
    node.classList.toggle('publicCard',shown);
    node.classList.toggle('pickable',selectable);
    node.setAttribute('aria-label',shown?name+' 已亮':selectable?'选择亮出 '+name:name);
    if(!selectable){
      node.removeAttribute('role');node.removeAttribute('tabindex');
      node.removeAttribute('aria-pressed');node.removeAttribute('title');
      node.onclick=node.onkeydown=null;
      return;
    }
    node.setAttribute('role','button');node.tabIndex=0;
    node.setAttribute('aria-pressed',String(chosen));
    node.title=(chosen?'取消选择 ':'选中 ')+name+'，确认后才亮牌';
    node.onclick=()=>{
      if(busy||state.game.num!==h.num)return;
      revealChoice^=1<<i;
      controls();
    };
    node.onkeydown=e=>{
      if(e.key==='Enter'||e.key===' '){
        e.preventDefault();if(!e.repeat)node.click();
      }
    };
  });
}
function confirmReveal(){
  if(!revealChoice||busy)return;
  const cards=['none','first','second','both'][revealChoice];
  const react=state.online&&state.react;
  if(react)tab='talk';
  send('show',{hand:state.game.num,cards,react});
}
function controls(){
  const h=state.game,o=h.legal;
  updatePockets();
  $('actions').replaceChildren();
  $('sizing').replaceChildren();$('sizing').hidden=true;
  $('caption').classList.toggle('ponder',!holding()&&(state.busy||h.turn===1&&!state.retry));
  if(holding()){
    $('caption').textContent='等你说完再出牌。';
    const resume=button('resume','你先出牌',goFirst);
    resume.dataset.draft='yes';
    resume.title='保留草稿，继续这一手。';
  }else if(state.beat==='ready'){
    $('caption').textContent='对手准备出牌';
    button('pause','等我说一句',listen);
  }else if(state.spoken){
    $('caption').textContent='对手说完再出牌';
    button('pause','等我说一句',listen);
  }else if(state.waitingReply){
    $('caption').textContent='对手在回你';
    if(hybrid()&&!state.keyPending)button('resume','先出牌',()=>send('bot',{early:true})).title='不用等回话，先让算法出这一步。';
  }else if(state.busy){
    $('caption').textContent=state.beat==='reply'?'对手在回你':state.beat==='heard'?'对手听见了':state.deciding==='key'?'对手在斟酌':'对手在看牌';
    button('pause','等我说一句',listen);
    if(hybrid())button('fast','这步先快打',()=>send('fast')).title='用本地建议出牌，已经发出的调用仍会消耗额度。';
  }else if(h.result){
    const bust=Math.min(...h.stacks)===0;
    const mine=(state.shown||[]).filter(Boolean),theirs=h.holes[1].filter(Boolean);
    const canShow=!h.show&&state.shown&&mine.length<2;
    const waiting=state.beat==='heard'||state.beat==='reply';
    let caption=h.show?(h.comparison||'你 · '+h.show[0]+'　/　对手 · '+h.show[1]):
      [theirs.length?'对手亮了 '+theirs.map(cardName).join(' '):'',
       canShow?(mine.length?'还可以点选另一张':'点选底牌，亮一张或两张'):mine.length?'你已亮牌':'弃牌不必亮牌'
      ].filter(Boolean).join('　·　');
    if(waiting)caption='对手在回你';
    if(canShow&&revealChoice){
      const picked=h.holes[0].filter((_,i)=>revealChoice&(1<<i)).map(cardName).join(' ');
      caption=picked+'　·　'+(state.online&&state.react?'亮牌接话 1 次请求':'只亮牌');
      button('showCards',revealChoice===3?'两张都亮':'亮这一张',confirmReveal);
    }
    $('caption').textContent=caption+(bust?'　·　本桌结束':'');
    button('next',bust?'重新开桌':waiting?'先发下一手　→':'下一手　→',bust?openSettings:()=>send('next'),'gold');
  }else if(h.turn===1){
    const personal=h.mode==='ai';
    if(personal){
      $('caption').textContent=state.retry?'这步没打出去，自动出牌已暂停。':state.baseMode?'对手在看牌':'旧桌 · 点一下出牌';
      if(state.retry||!state.baseMode)button('prompt',state.retry?'重试这一步':'请对手出牌',()=>talk(true),'gold');
      else button('pause','等我说一句',listen);
    }else if(state.retry){
      $('caption').textContent='刚才没能出牌，托管已暂停。';
      button('resume','交还算法',()=>send('bot',{resume:true}));
      button('retry','请模型重试',()=>talk(true),'gold');
    }else{
      $('caption').textContent=h.board.length&&h.bets.every(v=>v===0)?'对手在看公共牌':'轮到对手';
      if(hybrid())button('pause','等我说一句',listen);
    }
  }else{
    $('caption').textContent=o.raise?'':o.call===h.stacks[0]?'跟注要放入所有剩余筹码。':'对方的筹码已到上限，不能再加注。';
    const act=action=>send('act',{action});
    if('fold' in o)button('fold','弃牌',()=>act('fold'));
    button('stay',o.call?(o.call===h.stacks[0]?'全下跟注 ':'跟注 ')+number(o.call):'过牌',()=>act(o.call?'call':'check'),o.raise?'':'gold');
    if(o.raise){
      const raise=button('raise','',null,'gold');
      wager.mount($('sizing'),h,raise,total=>send('act',{action:'raise',total}),undefined,signalSizing);
    }
  }
  for(const id of ['choose','inviteBtn','start'])$(id).disabled=state.busy;
  $('reply').disabled=false;
}
function render(){
  const h=state.game;
  const phase=h.show?(h.history.some(s=>s.includes('全下'))?'全下摊牌':'摊牌'):h.street;
  $('hand').textContent='第 '+String(h.num).padStart(2,'0')+' 手';
  const steps=['翻牌前','翻牌','转牌','河牌','摊牌'];
  const index=h.show?4:steps.indexOf(h.street);
  const track=$('rounds');track.replaceChildren();
  steps.forEach((title,i)=>{
    const step=put(track,'span',i===index?phase:title,i===index?'now':i<index?'past':'');
    if(i===index)step.setAttribute('aria-current','step');
  });
  const feedback=salon.paint(h);
  document.querySelector('.play').dataset.street=h.board.length;
  $('saved').textContent=state.notice||'牌谱已保存';
  $('saved').title=state.record;
  controls();feed();
  try{feedback()}catch(e){console.error('桌面动效未完成',e)}
  schedule();
}
let talkTimer;
function showTableTalk(prior){
  const h=state.game,last=state.chat.at(-1),note=$('tableTalk');
  if(!state.online||h.result||h.num!==prior?.game?.num){
    note.hidden=true;clearTimeout(talkTimer);return;
  }
  if(!last||last[0]!==h.num||last[1]!=='对手'||last[2]===prior.chat.at(-1)?.[2])return;
  if(tab==='talk'){note.hidden=true;return}
  $('talkTab').classList.add('unread');
  clearTimeout(talkTimer);
  note.textContent=last[2];note.title='对手：'+last[2];note.hidden=false;
  talkTimer=setTimeout(()=>{note.hidden=true},Math.min(10000,3600+last[2].length*140));
}
function applyState(next,full=false){
  const prior=state;
  state=next;
  if(prior?.game?.num!==state.game?.num||!state.game?.result||state.game.show)revealChoice=0;
  else state.shown?.forEach((c,i)=>{
    if(!c)return;
    revealChoice&=~(1<<i);
    if(!prior.shown?.[i]){
      const node=document.querySelectorAll('#me .cards .card')[i];
      if(node){
        node.classList.add('justShown');
        setTimeout(()=>node.classList.remove('justShown'),360);
      }
    }
  });
  if(!state?.game){openSettings();return}
  if($('settings').open&&!prior?.game)$('settings').close();
  if(prior?.game&&prior.online!==state.online)tab=state.online?'talk':'log';
  if(prior?.game?.mode!==state.game.mode)paused=false;
  showTableTalk(prior);
  if(prior?.game?.num!==state.game.num) {paused=false;released=false}
  signalDraft();
  if(full||!prior?.game||prior.game.num!==state.game.num||
     state.busy!==prior.busy||state.game.history.length!==prior.game.history.length||
     state.game.holes[1].some((c,i)=>c&&!prior.game.holes[1][i])||
     state.shown?.some((c,i)=>c&&!prior.shown?.[i])){
    render();
  }else{
    // Don't reset the wager draft, an in-progress composition or the cards for a chat.
    if((prior.online!==state.online||prior.react!==state.react||prior.initiative!==state.initiative||prior.game.mode!==state.game.mode||prior.spoken!==state.spoken||
        prior.waitingReply!==state.waitingReply||prior.beat!==state.beat)&&state.game.turn!==0)controls();
    if(tab==='talk'||prior.online!==state.online)feed();else chatControls();
    schedule();
  }
}
async function send(cmd,args={}){
  if(busy)return;
  const online=['reply','move'].includes(cmd);
  busy=true;clearTimeout(timer);
  if(cmd==='act'||cmd==='next')$('actions').classList.add('taking');
  try{
    let next=await api(cmd,args);
    if(cmd==='new'||!state?.game){
      if(cmd==='new')$('line').value='';
      tab=next.online?'talk':'log';
    }
    pending='';busy=false;
    applyState(next,!online&&!['online','initiative','personal','banter','react'].includes(cmd));
  }catch(e){
    toast(e instanceof TypeError?'连接中断，请确认消息是否发出。':e.message);
    pending='';
    try{
      const latest=await api('state');
      const accepted=online&&latest.seq!==state?.seq&&latest.chat.at(-1)?.[2]===args.line;
      if(online&&!accepted&&args.line&&!$('line').value)$('line').value=args.line;
      busy=false;applyState(latest,!['online','initiative','personal','banter','react','reply'].includes(cmd));
    }catch{
      if(online&&args.line&&!$('line').value)$('line').value=args.line;
      $('caption').textContent='牌桌未连接，请从本地入口重新打开。';
    }
  }finally{
    busy=false;$('actions').classList.remove('taking');
  }
}
$('copy').onclick=async()=>{
  if(!state?.game)return;
  const h=state.game;
  const text=['同桌 · 第 '+h.num+' 手',...h.history,...(state.showLog?.[h.num]||[]),'玩家 '+h.stacks[0]+' / 对手 '+h.stacks[1]].join('\n');
  try{await navigator.clipboard.writeText(text);$('copy').textContent='已复制';setTimeout(()=>$('copy').textContent='复制复盘',3000)}
  catch{window.prompt('复制本手公开牌谱',text)}
};
const dialog=$('apiSettings');
function editApi(){
  if(!state||busy)return;
  $('apiUrl').value=state.endpoint;
  $('apiModel').value=state.model;
  $('apiKey').value='';
  $('apiError').textContent='';
  $('forgetApi').hidden=$('replaceNotice').hidden=!state.model;
  $('saveApi').textContent=state.model?'替换并启用':'启用模型接口';
  dialog.showModal();
  $('apiUrl').focus();
}
async function setApi(clear){
  if(busy)return;
  busy=true;
  $('forgetApi').disabled=$('saveApi').disabled=true;
  $('apiError').textContent='';
  try{
    const next=clear?await api('disconnect'):await api('configure',{
      url:$('apiUrl').value,model:$('apiModel').value,apiKey:$('apiKey').value
    });
    if(next.game)applyState(next);
    else state=next;
    if($('settings').open){
      $('online').checked=!!state.model;
      $('sitPersonal').checked=$('tease').checked=$('auto').checked=false;
      configure();
    }
    dialog.close();
  }catch(e){
    $('apiError').textContent=e instanceof TypeError?'本地牌桌未连接。':e.message;
  }finally{
    $('apiKey').value='';
    $('forgetApi').disabled=$('saveApi').disabled=false;
    busy=false;
  }
}
dialog.oncancel=e=>{if(busy)e.preventDefault()};
dialog.onclose=()=>{$('apiKey').value=''};
window.addEventListener('pagehide',()=>{$('apiKey').value=''});
$('setupApi').onclick=$('apiOpen').onclick=editApi;
$('saveApi').onclick=()=>setApi(false);
$('forgetApi').onclick=()=>setApi(true);
$('onlineNow').onclick=()=>send('online',{on:!state.online});
function configure(){
  $('modes').querySelectorAll('button').forEach(b=>{
    b.classList.toggle('chosen',b.dataset.choice===choice);
    b.setAttribute('aria-pressed',String(b.dataset.choice===choice));
  });
  const set=!!state.model,on=set&&$('online').checked,personal=set&&$('sitPersonal').checked;
  $('setupStatus').textContent=state.model||'可选 · 未配置';
  $('setupApi').title=state.endpoint||'配置自选模型';
  $('startMode').hidden=!set;
  $('watch').hidden=!set||personal;
  $('autoWatch').hidden=!on||personal;
  $('speakWatch').hidden=!(on||personal);
  $('speakWatch').querySelector('span').textContent=personal?'随出牌一起说':'每手最多 1 次';
  const use=personal?'每个决定请求一次模型，可随时拨回'+names[choice]+'档。':
    on?'本地算法快打，模型可参与聊天和出牌。':'纯本地对局，无需网络。可随时在设置里启用模型。';
  $('cost').textContent=use+((on||personal)?'\n模型服务商可能按使用量收费。':'')+(state.game?'\n换桌会结束当前牌局，保留牌谱。':'');
  $('start').textContent=(personal?'模型局':names[choice])+'入座 · 1,000 练习筹码';
}
function openSettings(){
  if(busy||!state)return;
  choice=state.baseMode||'mid';
  $('online').checked=!!state.model&&state.baseOnline;
  $('auto').checked=state.baseAuto;
  $('tease').checked=state.banter;
  $('sitPersonal').checked=state.game?.mode==='ai';
  $('seatTitle').textContent=state.game?'重新开一桌？':'选择对手难度';
  $('settings').querySelector('.close').hidden=!state.game;
  configure();$('settings').showModal();
  $('modes').querySelector('.chosen').focus({preventScroll:true});
}
$('settings').oncancel=e=>{if(!state?.game)e.preventDefault()};
$('choose').onclick=openSettings;
const options=$('deskOptions'),root=document.documentElement;
let currentTheme=root.dataset.theme;
function preview(name){root.dataset.theme=name}
$('preferences').onclick=$('opponentMode').onclick=e=>{
  if(!state?.game)return;
  clearTimeout(timer);clearTimeout(speakTimer);
  const fromLevel=e.currentTarget===$('opponentMode');
  options.classList.toggle('fromLevel',fromLevel);
  for(const b of options.querySelectorAll('[data-theme]'))b.setAttribute('aria-pressed',String(b.dataset.theme===currentTheme));
  options.showModal();
  if(fromLevel)$(state.model?'personal':'apiOpen').focus({preventScroll:true});
};
for(const b of options.querySelectorAll('[data-theme]')){
  b.onpointerenter=e=>{if(e.pointerType==='mouse')preview(b.dataset.theme)};
  b.onpointerleave=()=>preview(currentTheme);
  b.onfocus=()=>{if(b.matches(':focus-visible'))preview(b.dataset.theme)};
  b.onblur=()=>preview(currentTheme);
  b.onclick=async()=>{
    currentTheme=b.dataset.theme;
    preview(currentTheme);
    options.close();
    try{await api('theme',{name:currentTheme})}
    catch{toast('本次换好了，下次打开时可能记不住。')}
  };
}
options.onclose=()=>preview(currentTheme);
$('inviteBtn').onclick=()=>state.model?send('online',{on:true}):editApi();
$('help').onclick=()=>$('manual').showModal();
document.querySelectorAll('.close').forEach(b=>b.onclick=()=>b.closest('dialog').close());
$('modes').querySelectorAll('button').forEach(b=>b.onclick=()=>{choice=b.dataset.choice;configure()});
$('online').onchange=$('auto').onchange=$('sitPersonal').onchange=configure;
$('start').onclick=()=>{
  if(busy)return;
  $('settings').close();send('new',{mode:choice,online:$('online').checked||$('sitPersonal').checked,initiative:$('auto').checked,
    personal:$('sitPersonal').checked,banter:$('tease').checked});
};
$('logTab').onclick=()=>{tab='log';feed()};
$('talkTab').onclick=()=>{tab='talk';$('talkTab').classList.remove('unread');feed()};
$('personal').onclick=()=>{
  if(busy)return;
  options.close();
  send('personal',{on:state.game.mode!=='ai'});
};
$('react').onclick=()=>send('react',{on:!state.react});
$('banter').onclick=()=>send('banter',{on:!state.banter});
$('reply').onclick=()=>talk(false);
$('initiative').onclick=()=>send('initiative',{on:!state.initiative});
$('line').oninput=composingChanged;
$('line').oncompositionstart=()=>{composing=true;composingChanged()};
$('line').oncompositionend=()=>{composing=false;composingChanged()};
$('line').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();talk(false)}};
let lastPoll=0;
setInterval(async()=>{
  if(busy||checking||Date.now()-lastPoll<(state?.busy?120:state?.jobs||state?.speaking?240:4800))return;
  checking=true;lastPoll=Date.now();
  let latest;
  try{
    latest=await api('state');
    if(busy||!latest.game||latest.seq<(state?.seq??0))return;
    if(!state||latest.seq>state.seq||latest.revision>state.revision)applyState(latest);
  }catch(e){
    if(!latest)toast('牌桌已断开，请重新打开「同桌」。');
    else{console.error(e);toast('牌桌显示未更新，刷新页面可以继续。')}
  }finally{checking=false}
},165);
document.querySelectorAll('dialog').forEach(el=>el.addEventListener('close',()=>{if(state?.game)schedule()}));
$('help').addEventListener('click',()=>clearTimeout(timer));
$('choose').addEventListener('click',()=>clearTimeout(timer));
send('state');
