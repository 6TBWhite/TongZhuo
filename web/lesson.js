"use strict";
(()=>{
  const lesson=$('lesson'),practice=$('practice'),coach=$('coach'),size=$('lessonSize');
  let hand=null,loading=false;
  const face=c=>c[0].replace('T','10')+({h:'♥',d:'♦',c:'♣',s:'♠'})[c[1]];
  function option(label,fn,gold=false){
    const b=put(practice,'button',label,gold?'gold':'');
    b.onclick=fn;
    return b;
  }
  function finish(){lesson.close()}
  function reset(){request('guided')}
  async function request(op,action,total=0){
    if(loading)return;
    loading=true;
    $('lessonError').textContent='';
    try{
      hand=await api('lesson',{op,action,total,version:hand?.version});
      draw();
    }catch(e){
      $('lessonError').textContent=e.message+' ';
      put($('lessonError'),'button','重新练习').onclick=reset;
    }finally{loading=false}
  }
  function seat(id,i){
    const box=$(id);
    box.textContent=hand.names[i]+'　'+number(hand.stacks[i]);
    if(hand.button===i)put(box,'i','D','dealer').title='按钮位 · 小盲';
    const blind=i===hand.button?'小盲':'大盲';
    put(box,'small',blind+(hand.result?'':' · 本轮 '+hand.bets[i]));
  }
  function explain(title,words,tip){
    put(coach,'b',title);
    put(coach,'p',words);
    const note=put(coach,'p',tip,'lessonTip');
    note.hidden=true;
    $('tip').textContent='提示';
    $('tip').onclick=()=>{
      note.hidden=!note.hidden;
      $('tip').textContent=note.hidden?'提示':'收起提示';
      if(!note.hidden)note.scrollIntoView({block:'nearest'});
    };
  }
  function teach(h){
    const due=h.legal.call, opening=!h.undo;
    if(opening&&!h.free){
      explain('下方两张红桃是你的底牌，只有你能看到。',
      '让对手弃牌，或最后比五张牌赢，就能拿走中间的筹码，叫底池。双方各带 1,000。你拿按钮 D，自动下小盲 5，对手下大盲 10。翻牌前你先动：补 5 跟上、加注抬高门槛，或弃牌退出这一手。',
      '开局先放的叫盲注，D 是庄家。跟注只补差额；比如加到 30，你再放 25，对手可以跟、再加或者弃牌。点彩色筹码往上加，点数字能直接改。调好再按「加到」，才算出牌。');
    }else if(opening){
      explain('换座啦。这回对手拿 D，你坐大盲，牌也重新洗过了。',
      '翻牌前对手先动，刚补了 5。双方各下了 10，你可以过牌看翻牌，也可以加注。翻出公共牌以后，每轮都由你先说话。',
      '这手用普通牌桌的发牌和比牌规则，对手按新手档出牌。你看自己的两张牌，拿主意吧。');
    }else if(!h.free&&h.street==='翻牌'){
      const called=h.history.some(s=>s.startsWith('玩家 跟注'));
      explain((called?'你补齐了，对手没加。':'你加了注，对手跟上了。')+'前三张公共牌翻开了。',
      '中间的牌双方都能用。瞧，你的红桃 K 和桌上的黑桃 K 凑了一对。从翻牌起，单挑每轮都由大盲先动。对手过牌了，该你了。',
      '对手没下注，你也可以不出筹码，叫过牌。两人都过，就翻下一张。你若下注，对手要决定跟、加还是弃。');
    }else if(!h.free&&h.street==='转牌'){
      explain('第四张，红桃 8。数数看，连手里的你有几张红桃？',
      '四张，还差一张才是同花。对手先下了 '+due+'。'+(h.legal.raise?'想看最后一张，得跟上或加注。这回不能白看啦。':'筹码到头了，只能跟齐或弃牌。'),
      '跟注只补 '+due+'。加到指你这一轮一共放多少，不算上一轮的筹码。也可以弃牌，之前放进底池的就归对手。');
    }else if(!h.free&&h.street==='河牌'){
      explain('最后一张，红桃 4。你等的牌来了。',
      '对手先过牌。两张底牌和五张公共牌里挑最强的五张，红桃 K、Q、8、7、4 刚好是同花。你过牌就能看对手的底牌，也可以下注。',
      '这轮叫河牌，不会再发了。过牌能直接比大小；下注时对方可以跟、加或弃。两种走法都可以试。');
    }else{
      const first=h.bets[0]===0&&h.bets[1]===0;
      const street={翻牌:'三张公共牌',转牌:'第四张公共牌',河牌:'最后一张公共牌',翻牌前:'还没翻公共牌'}[h.street];
      const cost=due?'这轮对手比你多放了 '+due+'。跟注要补 '+due+'，也可以弃牌。'+(h.legal.raise?'想再加，就调下边的筹码数。':'已经到上限，不能再加。'):
        '现在还没有人下注。你可以过牌，把选择交给对手，也可以先下注。';
      explain((h.board.length?street+'，你现在是'+h.made+'。':'你刚加了注。')+(first?'翻牌后大盲先动，轮到你。':h.bets[0]?'对手又加了一次，轮到你了。':'你过牌后对手下了注，又轮到你。'),
        cost,!h.board.length?'两张底牌还凑不成五张，先看要补多少。加注的总数包含这一轮已经下的筹码。':h.street==='河牌'?'最后一轮了。两人都过牌或跟齐，就从七张里挑五张比大小。':'先看中间的公共牌，再看自己能凑什么。拿不准，点「牌型大小」对照一下。');
    }
  }
  function choices(h){
    const opts=h.legal;
    if('fold' in opts)option('弃牌',()=>request('act','fold')).dataset.action='fold';
    if('check' in opts)option('过牌',()=>request('act','check'));
    if('call' in opts)option('跟注 '+opts.call,()=>request('act','call'));
    if(!opts.raise)return;
    const raise=option('下注',null,true);
    const initial=h.free?opts.raise[0]:h.street==='翻牌前'?30:Math.floor(h.pot/2);
    wager.mount(size,h,raise,total=>request('act','raise',total),initial);
  }
  function recap(h){
    const net=h.stacks[0]-1000;
    const change=net===0?'不输不赢':(net>0?'净赢 ':'净输 ')+Math.abs(net);
    $('lessonPot').textContent='底池 '+h.pot+' 已结算　·　你'+change;
    const paid=-net;
    if(!h.show){
      const folded=h.history.at(-2).startsWith('玩家');
      explain(folded?'你弃牌了，这一手就到这里。':'对手弃牌。底池是你的了。',
        (folded?'你只损失先前放进去的 '+paid+'，不用再补注。':'不必摊牌也能赢，你拿走了底池里的 '+h.pot+'。')+'弃牌不用亮底牌。要看看另一种走法吗？',
        '实战到这里就收牌，不会补发公共牌。练习时可以退回刚才；想走到摊牌，就在带练里跟注或过牌。');
      option('退回再选',()=>request('undo'),true);
      option('从头带练',reset);
      if(h.free)option('再洗一手',()=>request('free'));
      return;
    }

    const line=net>0?'底池归你啦。看看金边圈出来的五张。':net<0?'这手对手赢了。摊开牌看看。':'双方打平了。';
    const why=h.free?h.why:'你的五张红桃是同花，对手那两张 7 加桌上的 7 是三条。同花赢。';
    const contribution=h.pot/2;
    const early=h.history.some(s=>s.includes('全下'));
    explain(line,(early?'全下跟齐了，剩下的牌直接发完。':'')+why+' 底池 '+h.pot+' 里，你自己放了 '+contribution+'，所以你'+change+'。',
      '金边标出你用到的五张。'+(early?'全下就是把剩下的筹码全放进去，跟齐后双方都不必再下注。':'七张挑五张，底牌可以用两张、一张，甚至不用。'));
    for(const [i,list] of h.best.entries())put(coach,'div',(i?'对手':'玩家')+' · '+h.show[i]+'　'+list.map(face).join('　'),'bestLine');
    const keys=new Set(h.best[0]);
    for(const [id,list] of [['community',h.board],['yourCards',h.holes[0]]]){
      list.forEach((c,i)=>{if(keys.has(c))$(id).children[i].classList.add('best')});
    }
    if(!h.free){
      option('再试一种打法',reset);
      option('换座 · 自己打一手',()=>request('free'),true);
    }else{
      option('从头带练',reset);
      option('再洗一手',()=>request('free'));
      option('回到普通牌桌',finish,true);
    }
  }
  function draw(){
    const h=hand;
    $('lessonMode').textContent=(h.free?'第二手　/　独立练习':'第一手　/　入门带练')+'　·　练习筹码';
    $('lessonTitle').textContent=h.result?(h.show?'摊牌 · 比最强的五张':'弃牌 · 不必亮牌'):
      h.street+' · '+(h.free?'这回你来拿主意':({翻牌前:'先认座位',翻牌:'凑到一对',转牌:'跟，还是加？',河牌:'最后一张'})[h.street]);
    seat('theirStack',1);seat('yourStack',0);
    $('lessonPot').textContent='底池 '+number(h.pot)+'　·　轮到你';
    cards($('theirCards'),h.holes[1],2,true);
    cards($('yourCards'),h.holes[0],2);
    cards($('community'),h.board,5);
    $('backStep').disabled=!h.undo;
    for(const el of [coach,practice,size])el.replaceChildren();
    size.hidden=true;
    const recent=h.events.filter(s=>/^(玩家|对手) (跟注|过牌|加到|下注|弃牌)/.test(s));
    if(h.result&&h.show)put(coach,'div','回看你的走法：'+h.history.filter(s=>/^玩家 (过牌|跟注|下注|加到)/.test(s)).map(s=>s.slice(3)).join(' → '),'steps');
    else if(recent.length)put(coach,'div',recent.join('　→　'),'steps');
    if(h.result)recap(h);
    else{teach(h);choices(h)}
    lesson.scrollTop=0;
  }
  const examples=[
    ['同花顺','9h Th Jh Qh Kh','同一花色连五张'],
    ['四条','8h 8d 8c 8s Ks','四张相同点数'],
    ['葫芦','Qs Qh Qd 5d 5s','三条加一对'],
    ['同花','Kh Qh 8h 7h 4h','五张同花色'],
    ['顺子','9s Td Jc Qs Kh','五张连续点数'],
    ['三条','7s 7d 7h Ks 8h','三张相同点数'],
    ['两对','Kd Ks 7h 7s 2c','两组对子'],
    ['一对','Kh Ks Qd 7h 2c','一组对子'],
    ['高牌','As Qh 9c 5d 2s','都没有，先比最大牌']
  ];
  for(const [name,list,note] of examples){
    const row=put($('examples'),'div','');
    put(row,'b',name);
    const pieces=put(row,'div','');
    for(const card of list.split(' ')) put(pieces,'span',(card[0]==='T'?'10':card[0])+({h:'♥',d:'♦',c:'♣',s:'♠'})[card[1]],'hd'.includes(card[1])?'red':'');
    put(row,'small',note);
  }
  $('learn').onclick=()=>{clearTimeout(timer);lesson.showModal();if(!hand)reset()};
  $('exitLesson').onclick=finish;
  $('ranks').onclick=$('ruleRanks').onclick=()=>$('rankSheet').showModal();
  $('closeRanks').onclick=()=>$('rankSheet').close();
  $('backStep').onclick=()=>{request('undo')};
  lesson.addEventListener('close',()=>{$('learn').textContent='继续教程'});
})();
