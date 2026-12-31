"use strict";
// Review is a separate viewer. Its buttons never submit a live bet.
const reviewDesk=(()=>{
  const box=$('reviewDesk'),list=$('reList');
  let tape,pos=0,branch=null,waiting=false,quote=null;
  function link(parent,n){
    const el=put(parent,'button','回看这手　↗','reviewLink');
    el.onclick=()=>open(n);
  }
  const trail=[];
  function mount(next,step){
    tape=next;branch=null;
    list.replaceChildren();
    tape.frames.forEach((f,i)=>{
      const item=put(list,'button','','reStep-'+f.kind);
      put(item,'small',f.kind==='talk'?'聊':f.at||'发牌');
      put(item,'span',f.line);
      if(tape.echoes?.[i]){
        item.classList.add('hasEcho');
        item.title='这一步可以对照前面的牌';
        item.setAttribute('aria-label',item.textContent+'，可对照旧手');
      }
      item.onclick=()=>{if(!waiting){branch=null;draw(i)}};
    });
    if(!box.open)box.showModal();
    draw(step);
  }
  async function open(n,step){
    const jump=step!==undefined,from=tape;
    if(waiting||box.open!==jump)return;
    waiting=true;clearTimeout(timer);
    try{
      const next=await api('review',{hand:n});
      if(jump){
        if(!box.open||tape!==from)return;
        if(!next.frames[step])throw Error('找不到当时那一步了。');
        trail.push({tape:from,pos});
      }else trail.length=0;
      mount(next,step??next.frames.length-1);
      if(jump)$('reBack').focus({preventScroll:true});
    }catch(e){
      if(box.open)$('reLine').textContent=e.message;
      else{toast(e.message);schedule()}
    }finally{waiting=false}
  }
  $('reBack').onclick=()=>{
    if(waiting||!trail.length)return;
    const saved=trail.pop();
    mount(saved.tape,saved.pos);
    list.children[pos].focus({preventScroll:true});
  };
  function compare(f){
    const row=$('reCompare'),back=$('reBack'),previous=trail.at(-1);
    back.hidden=!previous||!!branch;
    if(previous)back.textContent='← 回第 '+previous.tape.num+' 手';
    row.replaceChildren();row.hidden=true;
    if(branch||!tape.echoes)return;
    const echo=tape.echoes[pos];
    if(echo){
      row.hidden=false;
      put(row,'span',echo.label);
      for(const {hand,step} of echo.links){
        const button=put(row,'button','第 '+hand+' 手 ↗');
        button.title='回看第 '+hand+' 手的原动作';
        button.onclick=()=>open(hand,step);
      }
    }else if(f.result&&!previous){
      const i=Number(Object.keys(tape.echoes).at(-1));
      if(!Number.isInteger(i))return;
      row.hidden=false;
      put(row,'span','这桌出现过相似的局面');
      const button=put(row,'button','看'+tape.frames[i].at+'那一步 →');
      button.onclick=()=>{draw(i);list.children[i].focus({preventScroll:true})};
    }
  }
  function board(f){
    salon.cardRow($('reOpp'),f.holes[1],2,true);
    salon.cardRow($('reMe'),f.holes[0],2,true);
    salon.cardRow($('reCards'),f.board,5,false);
    for(const i of [0,1]){
      $('reStack'+i).textContent=number(f.stacks[i]);
      if(f.button===i)put($('reStack'+i),'i','D','dealer').title='按钮位 · 小盲';
      $('reBet'+i).textContent=f.show?f.show[i]:f.bets[i]?'本轮 '+number(f.bets[i]):'';
    }
    $('rePot').textContent=(f.result?'本手底池 ':'底池 ')+number(f.pot);
  }
  function draw(i){
    if(!tape||i<0||i>=tape.frames.length)return;
    pos=i;
    const f=branch||tape.frames[pos];
    board(f);compare(f);
    const active=list.children[pos];
    list.querySelector('[aria-current]')?.removeAttribute('aria-current');
    active.setAttribute('aria-current','step');
    list.scrollTop=active.offsetTop-(list.clientHeight-active.clientHeight)/2;
    $('reNum').textContent='第 '+tape.num+' 手　/　'+(branch?'另试一种打法':'牌谱回放');
    $('reviewTitle').textContent=(f.show?'摊牌':f.street)+' · '+(f.result?'本手结束':f.turn?'轮到对手':'轮到你了');
    $('reTools').hidden=!!branch;
    $('reTry').hidden=!branch;
    $('rePrev').disabled=pos===0;
    $('reNext').disabled=pos===tape.frames.length-1;
    $('rePos').textContent=(pos+1)+' / '+tape.frames.length;
    $('reAsk').hidden=!state.online||f.actor!==1||pos<tape.askFrom;
    const lastChoice=decisionIndex();
    $('reFork').hidden=lastChoice<0;
    $('reFork').textContent=f.turn===0?'从这里试打':'换个打法';
    $('reFork').title=f.turn===0?'用这一步的局面另打一次':'回到上次轮到你的地方，另打一次';
    const old=tape.frames[pos-1];
    $('reLine').textContent=branch?(f.events.join('　')||'这里开始另打一手，原桌筹码不动。'):
      f.line+(f.result&&f.kind==='play'?'　·　'+f.result:old&&f.at&&old.street!==f.street?'　→　'+f.street:'');
    if(branch)practice(f);
  }
  function practice(f){
    const moves=$('reMoves');
    moves.replaceChildren();
    $('reNote').textContent='本地'+f.mode+'陪练 · 保留原手公开的底牌，没亮的牌和后续公共牌重新发。';
    if(f.result){
      $('reNote').textContent='试打结束 · 从这一步起，手里筹码变化 '+(f.change>0?'+':'')+number(f.change)+'。不计入原桌。';
      return;
    }
    function opt(label,action,cls=''){
      const b=put(moves,'button',label,cls);
      b.onclick=()=>tryMove({action,version:f.version});
      return b;
    }
    if('fold' in f.legal)opt('弃牌','fold');
    if(f.legal.call)opt('跟注 '+f.legal.call,'call');else opt('过牌','check');
    if(f.legal.raise){
      const [lo,hi]=f.legal.raise;
      const input=put(moves,'input','');
      input.type='number';input.min=lo;input.max=hi;input.value=lo;input.required=true;
      input.setAttribute('aria-label','本轮投入总额 '+lo+' 至 '+hi);
      const b=opt(Math.max(...f.bets)?'加到':'下注','raise','gold');
      b.onclick=()=>{if(input.reportValidity())tryMove({action:'raise',total:input.valueAsNumber,version:f.version})};
      input.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();b.click()}};
    }
  }
  async function tryMove(args){
    if(waiting)return;
    waiting=true;
    try{
      const res=await api('practice',args);
      if(box.open){branch=res;draw(pos)}
    }catch(e){$('reLine').textContent=e.message}
    finally{waiting=false}
  }
  function decisionIndex(){
    let i=pos;
    while(i>=0&&tape.frames[i].turn!==0)i--;
    return i;
  }
  $('reFork').onclick=()=>{
    const i=decisionIndex();if(waiting||i<0)return;
    draw(i);tryMove({op:'start',hand:tape.num,step:i});
  };
  $('reReturn').onclick=()=>{if(!waiting){branch=null;draw(pos)}};
  $('rePrev').onclick=()=>{if(!waiting)draw(pos-1)};
  $('reNext').onclick=()=>{if(!waiting)draw(pos+1)};
  box.onkeydown=e=>{
    if(branch||waiting||!['ArrowLeft','ArrowRight'].includes(e.key))return;
    e.preventDefault();draw(pos+(e.key==='ArrowLeft'?-1:1));
  };
  $('reAsk').onclick=()=>{
    const field=$('line'),f=tape.frames[pos];
    if(revealChoice){$('reLine').textContent='已选中要亮的底牌。请先亮牌或取消选择，再提问。';return}
    if(field.value.trim()){ $('reLine').textContent='聊天框里还有草稿，先给你留着。';return }
    const prefix='第'+tape.num+'手'+f.at+'，你'+f.line.replace(/^对手\s*/,'').replace(/ · 全下$/,'');
    field.value=prefix+'那一步，是怎么想的？';
    quote={prefix,hand:tape.num,step:pos};
    box.close();$('talkTab').click();composingChanged();field.focus();
  };
  function reference(line){
    if(quote&&line.startsWith(quote.prefix))return {hand:quote.hand,step:quote.step};
  }
  box.addEventListener('close',()=>{tape=null;branch=null;trail.length=0;list.replaceChildren();$('reCompare').replaceChildren();schedule()});
  return {link,reference,open,clear:()=>{quote=null}};
})();
