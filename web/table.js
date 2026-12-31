"use strict";
// This view knows only the public table and the player's own cards.
const salon=(()=>{
  const by=id=>document.getElementById(id);
  let last=null, revealTimer, payoutTimer;
  const motion=by('motion'),reduced=matchMedia('(prefers-reduced-motion: reduce)');
  let enabled=!reduced.matches;
  const live=new Set();
  function stop(){
    clearTimeout(revealTimer);clearTimeout(payoutTimer);
    document.querySelector('.stage').classList.remove('revealing','paying');
    for(const a of live)a.cancel();
    live.clear();
    document.querySelectorAll('.traveller').forEach(el=>el.remove());
  }
  function preference(){
    motion.setAttribute('aria-pressed',String(enabled));
    if(!enabled)stop();
  }
  preference();
  motion.onclick=()=>{enabled=!enabled;preference()};
  reduced.addEventListener('change',()=>{enabled=!reduced.matches;preference()});
  window.addEventListener('resize',stop);
  document.addEventListener('visibilitychange',()=>{if(document.hidden)stop()});
  const curve='cubic-bezier(.19,.75,.24,1)';
  function play(el,frames,duration,delay=0,easing=curve){
    if(!el||!enabled)return;
    const a=el.animate(frames,{duration,delay,easing,fill:'backwards'});
    live.add(a);
    a.oncancel=a.onfinish=()=>{live.delete(a);if(el.classList.contains('traveller'))el.remove()};
  }
  const pips={
    2:[[0,0],[0,4]],
    3:[[0,0],[0,2],[0,4]],
    4:[[-1,0],[1,0],[-1,4],[1,4]],
    6:[[-1,0],[1,0],[-1,2],[1,2],[-1,4],[1,4]],
    8:[[-1,0],[1,0],[-1,1.33],[1,1.33],[-1,2.67],[1,2.67],[-1,4],[1,4]]
  };
  pips[5]=pips[4].concat([[0,2]]);
  pips[7]=pips[6].concat([[0,1]]);
  pips[9]=pips[8].concat([[0,2]]);
  pips.T=pips[8].concat([[0,.7],[0,3.3]]);
  function front(node,code){
    const r=code[0],s=({s:'♠',h:'♥',d:'♦',c:'♣'})[code[1]],rank=r==='T'?'10':r;
    const label='<text x="15" y="27" font-size="'+(r==='T'?21:27)+'" font-weight="bold">'+rank+'</text><text x="15" y="47" font-size="21">'+s+'</text>';
    const ink=(x,y,n,down=false)=>'<text transform="translate('+x+' '+y+') rotate('+(down?180:0)+')" y="'+n*.34+'" font-size="'+n+'">'+s+'</text>';
    let art='';
    if(pips[r]){
      art=pips[r].map(([x,y])=>ink(50+x*11.7,24+23*y, r==='2'?34:22,y>2)).join('');
    }else if(r==='A'){
      art='<path d="M50 24L80 70 50 116 20 70Z M50 32L75 70 50 108 25 70Z" stroke="#b6995b" stroke-width="1.4" fill="none"/>'+ink(50,70,51);
    }else{
      const royal={
        K:'<path d="M31 33l10 5 9-15 9 15 10-5-6 15H37Z"/><path d="M37 51H63M50 22V12M45 17H55"/>',
        Q:'<path d="M32 34Q44 45 50 26Q56 45 68 34L63 48H37Z"/><circle cx="32" cy="32" r="3"/><circle cx="50" cy="23" r="3"/><circle cx="68" cy="32" r="3"/><path d="M38 51H62"/>',
        J:'<path d="M36 51L62 19Q69 40 51 44L54 39Z"/><path d="M36 51L48 30 48 36 60 20" fill="none"/>'
      }[r];
      art='<g fill="#d8aa57" stroke="#9b7136" stroke-width="1.7">'+royal+'<g transform="rotate(180 50 70)">'+royal+'</g></g>'+ink(50,70,40);
    }
    node.innerHTML='<svg viewBox="0 0 100 140" fill="currentColor" text-anchor="middle" aria-hidden="true">'+label+'<g transform="rotate(180 50 70)">'+label+'</g>'+art+'</svg>';
    node.setAttribute('aria-label',rank+s);
  }
  function cardRow(el,values,n,covered){
    const items=[];
    for(let i=0;i<n;i++){
      const code=values[i],key=code||(covered?'back':'slot');
      let piece=el.children[i];
      if(piece?.dataset.key!==key){
        const replacement=document.createElement('div');
        replacement.dataset.key=key;
        replacement.className='card'+(!code?(covered?' back':' empty'):'hd'.includes(code[1])?' red':'');
        if(code)front(replacement,code);
        else if(covered)put(replacement,'b','❀');
        else put(replacement,'i','✧');
        if(piece)piece.replaceWith(replacement);else el.append(replacement);
        piece=replacement;
      }
      piece.classList.remove('best','dim');
      items.push(piece);
    }
    return items;
  }
  function chips(box,amount){
    box.replaceChildren();
    if(!amount)return;
    const count=Math.min(6,Math.max(1,Math.ceil(Math.log2(amount/5+1))));
    for(let i=0;i<count;i++)put(box,'i','','counter');
    box.dataset.value=amount>=200?'gold':amount>=40?'blue':'red';
  }
  function seat(h,i,winner){
    const row=by(i?'opp':'me');
    if(!row.children.length){
      row.innerHTML='<div class="person"><b></b><span></span></div><div class="cards"></div><div class="stake"><div class="pile"></div><small></small></div>';
    }
    const person=row.firstChild,bet=row.lastChild;
    person.className='person'+(i===h.turn?' on':'')+(i===winner?' won':'');
    const name=person.firstChild;
    name.textContent=h.names[i];
    if(i===h.button)put(name,'i','D','dealer').title='庄家 / 小盲';
    person.lastChild.textContent=number(h.stacks[i]);
    person.lastChild.title='手里还剩 '+number(h.stacks[i])+' 筹码';
    person.lastChild.dataset.before=number(h.result?h.stacks[i]-(h.net===0?h.pot/2:winner===i?h.pot:0):h.stacks[i]);
    chips(bet.firstChild,h.bets[i]);
    bet.classList.toggle('readout',!!h.show||!h.bets[i]);
    const blind=!h.board.length&&!h.history.slice(1).some(line=>line.startsWith(h.names[i]+' '));
    bet.lastChild.textContent=h.show?h.show[i]:h.bets[i]?(blind?(i===h.button?'小盲 ':'大盲 '):'本轮 ')+number(h.bets[i]):i===0&&h.made?h.made:'';
    return cardRow(row.children[1],h.holes[i],2,true);
  }
  const mid=el=>{const r=el.getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]};
  function toss(a,b,amount,delay,payout=false){
    if(!amount||!enabled)return;
    const [x,y]=mid(a),[u,v]=mid(b),dx=u-x,dy=v-y;
    const count=payout?5:Math.min(4,1+Math.floor(Math.log10(amount)));
    for(let i=0;i<count;i++){
      const c=put(document.body,'div','','traveller pile');
      c.style.left=x+'px';c.style.top=y+'px';
      chips(c,Math.min(amount,50));
      if(i%2)c.dataset.value='gold';
      const tr=(px,py,r)=>'translate3d('+px+'px,'+py+'px,0) rotate('+r+'deg)';
      play(c,[{transform:tr(0,0,0),opacity:0},{opacity:1,offset:.1},
        {transform:tr(dx*.48+(i-1)*6,dy*.48-16,-11),offset:.45},
        {transform:tr(dx,dy,5),opacity:1,offset:.88},
        {transform:tr(dx,dy-2,0),opacity:0}],payout?465:315,delay+i*32,'cubic-bezier(.27,.52,.49,.98)');
    }
  }
  function turnCard(el,delay,fly=false,covered=false){
    const pack=document.querySelector('.pack');
    const d=mid(pack.offsetWidth?pack:by('pot')),[x,y]=mid(el);
    const tr=(dx,dy,angle,flip,scale=1)=>'perspective(700px) translate3d('+dx+'px,'+dy+'px,0) rotateZ('+angle+'deg) rotateY('+flip+'deg) scale('+scale+')';
    const facing=tr(0,0,0,0);
    const start=fly?tr(d[0]-x,d[1]-y,12,0,.73):tr(0,0,0,0);
    if(covered){
      play(el,[{transform:start,opacity:0},{opacity:1,offset:.12},{transform:tr(-3,0,-2,0),offset:.83},{transform:facing}],310,delay);
      return;
    }
    const back=put(document.body,'div','','traveller card back');
    put(back,'b','❀');
    const r=el.getBoundingClientRect();
    Object.assign(back.style,{position:'fixed',left:r.left+'px',top:r.top+'px',width:r.width+'px',height:r.height+'px'});
    // Keep the moving back outside the layout and swap at the thin edge.

    const first=fly?225:135;
    play(back,[{transform:start,opacity:fly?0:1},{opacity:1,offset:.15},{transform:tr(0,-3,0,90),opacity:1}],first,delay,'ease-in');
    play(el,[{transform:tr(0,-3,0,-90),opacity:0},{opacity:1,offset:.05},{transform:tr(0,-1,0,4),offset:.83},{transform:facing}],180,delay+first,'ease-out');
  }
  function animate(h,prev,rows,board,winner,deal){
    if(!enabled||document.hidden||(deal&&h.history.length>1))return;
    const pot=by('pot'),target=pot.querySelector('.pile'),status=by('status');
    const piles=[by('me'),by('opp')].map(node=>node.querySelector('.stake'));
    const seats=[by('me').firstChild,by('opp').firstChild];
    if(deal){
      const first=1-h.button;
      for(let i=0;i<4;i++){
        const seat=(first+i)%2;
        turnCard(rows[seat][Math.floor(i/2)],i*74,true,seat===1&&!h.show);
      }
      if(!h.board.length&&!h.result)for(let j=0;j<2;j++)toss(seats[j],piles[j],h.bets[j],j*85);
    }
    const paid=deal?0:h.pot-prev.pot;
    if(paid>0&&prev.turn!=null){
      toss(h.bets[prev.turn]?piles[prev.turn]:seats[prev.turn],target,paid,0);
      play(pot,[{transform:'scale(1)'},{transform:'scale(1.09)'},{transform:'scale(1)'}],210,250);
    }
    const start=deal?0:prev.board.length;
    const stagger=paid>0?150:0;
    // A runout is three streets, not one five-card flip.
    let boardEnd=stagger,offset=stagger;
    for(let i=start;i<h.board.length;i++){
      if(i>start)offset+=i>=3?425:68;
      turnCard(board[i],offset,true);
      boardEnd=offset+405;
    }
    if(h.board.length>start&&!h.result)
      play(document.querySelector('#me .readout'),[{opacity:0},{opacity:1}],165,boardEnd-70);
    if(deal||h.street!==prev.street)play(by('hand'),[{opacity:.2,transform:'translateY(5px)'},{opacity:1,transform:'none'}],260,stagger);
    let done=0;
    if(h.result){
      if(h.show){
        if(h.board.length>start)boardEnd+=135;
        rows[1].forEach((c,i)=>turnCard(c,boardEnd+65*i));
        done=boardEnd+390;
        const scene=document.querySelector('.stage');
        scene.classList.add('revealing');
        revealTimer=setTimeout(()=>scene.classList.remove('revealing'),done);
        for(const label of document.querySelectorAll('.seat .stake'))play(label,[{opacity:0},{opacity:1}],180,done);
      }
      const scene=document.querySelector('.stage');
      scene.classList.add('paying');
      payoutTimer=setTimeout(()=>scene.classList.remove('paying'),done+380);
      for(let i=0;i<2;i++)if(winner===i||winner===-1){
        toss(target,seats[i],h.pot,done+85,true);
        play(seats[i],[{transform:'translateY(0)'},{transform:'translateY(-4px)'},{transform:'none'}],365,done+366);
      }
      play(by('caption'),[{opacity:0},{opacity:1}],190,done);
    }
    play(status,[{opacity:0,transform:'translateY(5px)'},{opacity:1,transform:'none'}],185,done);
  }
  // Use public actions, not chat or the final log line: a call may also deal a new street.
  function turnSummary(h,winner){
    const bar=by('turnbar'),flag=by('turnFlag'),status=by('status');
    const mine=h.turn===0,done=!!h.result;
    bar.hidden=false;
    bar.dataset.turn=done?'end':mine?'me':'opp';
    flag.textContent=done?(h.show?'摊牌':'本手结束'):mine?'轮到你了':'轮到对手';
    const moves=h.recent||[];
    const describe=m=>({
      fold:'弃牌',check:'过牌',call:'跟注 '+number(m.paid),
      raise:'加到 '+number(m.total),bet:'下注 '+number(m.total)
    })[m.action]+(m.allIn?' · 全下':'');
    const name=i=>i?'对手':'你';
    const first=h.board.length?1-h.button:h.button;
    status.replaceChildren();
    status.title=moves.map(m=>m.street+' · '+name(m.actor)+describe(m)).join('\n');
    if(done){
      const last=moves.at(-1);
      if(last)put(status,'div',name(last.actor)+' '+describe(last),'finishMove');
      put(status,'strong',winner===-1?'平分底池':(winner===0?'你赢了　+':'对手赢了　你 −')+number(Math.abs(h.net)));
      return;
    }
    for(const i of [first,1-first]){
      const seat=put(status,'div','','callSeat');
      seat.dataset.seat=i;
      put(seat,'strong',name(i),'callName');
      const move=moves.find(m=>m.actor===i&&m.street===h.street);
      const paid=h.bets[i],due=h.legal.call||0;
      const blind=!h.board.length&&!move?(i===h.button?'小盲 ':'大盲 ')+number(paid):'';
      if(i!==h.turn){
        put(seat,'div',move?describe(move):blind||(i?'等你':'后手'),move||blind?'':'muted');
      }else if(i===0){
        put(seat,'strong',due?(due===h.stacks[0]?'全下跟注 ':'跟注差 ')+number(due):'可过牌','callPrice');
      }else{
        put(seat,'div','在想','muted');
      }
    }
  }
  function paint(h){
    const prev=last,deal=!prev||prev.num!==h.num;
    if(!deal&&prev.history.length===h.history.length){
      // A voluntary reveal is not another showdown. Only flip the new cards.
      if(!h.result||h.show)return ()=>{};
      last=h;
      const hand=cardRow(by('opp').children[1],h.holes[1],2,true);
      return ()=>{
        if(!enabled||document.hidden)return;
        let delay=0;
        h.holes[1].forEach((code,i)=>{
          if(code&&!prev.holes[1][i]){turnCard(hand[i],delay);delay+=115}
        });
      };
    }
    last=h;
    stop();
    const winner=!h.result?null:h.net===0?-1:h.net>0?0:1;
    const rows=[seat(h,0,winner),seat(h,1,winner)];
    const board=cardRow(by('board'),h.board,5,false);
    const stage=document.querySelector('.stage');
    stage.classList.toggle('settled',!!h.result);
    stage.classList.toggle('folded',!!h.result&&!h.show);
    if(h.show&&h.best){
      const winning=new Set(h.best[winner===1?1:0]);
      for(const c of [...rows[0],...rows[1],...board]){
        if(winning.has(c.dataset.key))c.classList.add('best');
      }
    }
    const pot=by('pot');
    pot.replaceChildren();
    const stack=put(pot,'div','','pile');
    chips(stack,h.pot);
    put(pot,'span',h.result?'本手底池':'总底池');
    put(pot,'strong',number(h.pot));
    if(h.invested){
      for(const i of [1,0]){
        const item=put(pot,'div','','portion');
        item.dataset.seat=i;
        put(item,'b',i?'对手':'你');
        put(item,'span',number(h.invested[i]));
        if(!h.result&&h.board.length&&h.bets[i])put(item,'small','(+'+number(h.bets[i])+')');
      }
    }
    pot.title='每人这手共投入多少。括号是其中本轮已下的筹码，不另加。';
    turnSummary(h,winner);
    if(h.turn===0&&enabled&&!document.hidden){
      play(by('turnFlag'),[{transform:'translateY(3px)',opacity:.72},{transform:'translateY(0)',opacity:1}],230,0);
    }
    return ()=>animate(h,prev,rows,board,winner,deal);
  }
  return {paint,cardRow};
})();
