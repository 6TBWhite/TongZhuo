"use strict";
// The tray edits a local draft only. The only way out is the separate action button.
const wager = (() => {
  function button(parent,label,cls,title,click){
    const b=put(parent,'button',label,cls);
    b.type='button';b.title=title;b.setAttribute('aria-label',title);b.onclick=click;
    return b;
  }
  function mount(box,h,commit,submit,initial,onAdjust){
    const [low,high]=h.legal.raise, paid=h.bets[0], due=h.legal.call||0;
    const whole=h.pot+due, current=Math.max(...h.bets);
    const label=current?'加到':'下注',allIn=high===h.stacks[0]+paid;
    const lesson=box.id==='lessonSize';
    const id=s=>lesson?'lesson-'+s:s;
    const clamp=n=>Math.max(low,Math.min(high,n));
    box.replaceChildren();
    box.hidden=false;
    box.classList.add('wager');
    box.setAttribute('role','group');
    box.setAttribute('aria-label','调筹码，确认出牌前都可以改');
    const rack=put(box,'div','','rack');
    const dial=put(box,'div','','dial');
    const shortcuts=put(box,'div','','shortcuts');
    const info=lesson?put(box,'output','','projection'):document.createElement('small');
    info.id=id('projection');info.setAttribute('aria-live','polite');
    const history=[];
    let amount=clamp(initial??low), valid=true, lastOK=amount;
    let selected=null;
    const accept=n=>{
      if(n===lastOK)return;
      history.push(lastOK);
      if(history.length>60)history.shift();
      lastOK=n;
    };
    const move=(n,remember=true)=>{
      const next=clamp(n);
      if(remember)accept(next);else lastOK=next;
      selected=null;
      field.value=String(next);
      update(next,true);
      onAdjust?.();
    };
    const step=(d,remember=true)=>{
      if(valid&&clamp(amount+d)===amount)return;
      if(valid)accept(amount);
      move(lastOK+d,remember);
    };
    const coins=[5,10,50,100].map(value=>{
      const coin=button(rack,'','denom','加 '+value+'，右键减 '+value,e=>step(e.shiftKey?-value:value));
      coin.dataset.add=value;
      put(coin,'span','+'+value);
      coin.oncontextmenu=e=>{e.preventDefault();step(-value)};
      return coin;
    });
    const undo=button(rack,'','rewind','撤回上一次调额',()=>{
      if(!valid||amount!==lastOK)move(lastOK,false);
      else if(history.length)move(history.pop(),false);
    });
    undo.id=id('undoSize');
    undo.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 4 3 9l5 5M3 9h11a6 6 0 0 1 0 12h-4"/></svg>';
    function stepKey(direction){
      const key=button(dial,direction>0?'+':'−','step',direction>0?'加 1，长按连续增加':'减 1，长按连续减少',e=>{
        if(!held||!e.detail)step(direction*(e.shiftKey?10:1));
        held=false;
      });
      key.dataset.step=direction;
      let held=false,timer;
      const stop=()=>clearTimeout(timer);
      key.onpointerdown=e=>{
        if(e.button!==0)return;
        held=false;stop();
        key.setPointerCapture(e.pointerId);
        const again=()=>{
          if(!key.isConnected||document.hidden||!key.hasPointerCapture(e.pointerId))return;
          const before=lastOK;
          step(direction*(e.shiftKey?10:1),!held);
          held=true;
          if(lastOK!==before)timer=setTimeout(again,85);
        };
        timer=setTimeout(again,380);
      };
      key.onpointerup=key.onpointercancel=key.onlostpointercapture=stop;
      return key;
    }
    const minus=stepKey(-1);
    const well=put(dial,'div','','well');
    const drum=put(well,'div','','drum');drum.setAttribute('aria-hidden','true');
    const digits=Array.from({length:4},()=>put(put(drum,'div','','cell'),'span',''));
    const field=put(well,'input','','amount');
    field.id=id('amount');
    field.type='text';field.inputMode='numeric';field.autocomplete='off';field.spellcheck=false;
    field.setAttribute('role','spinbutton');
    field.setAttribute('aria-label',label+'的总额');
    field.setAttribute('aria-valuemin',low);field.setAttribute('aria-valuemax',high);
    field.setAttribute('aria-describedby',info.id);
    field.title='点数字直接输入，滚轮或 ↑ ↓ 微调，按住 Shift 每次调 10';
    const plus=stepKey(1);
    const presets=[
      ['min','最小',low],['half','半池',clamp(current+Math.round(whole/2))],
      ['full','满池',clamp(current+whole)],['max',allIn?'全下':'上限',high]
    ].map(([ref,text,value])=>{
      const b=button(shortcuts,text,'shortcut',text+' · '+label+' '+value,()=>{
        move(value);selected=b;highlight();
      });
      b.id=id(ref);
      return b;
    });
    function highlight(){
      for(const b of presets)b.setAttribute('aria-pressed',String(b===selected));
    }
    function update(n,animate){
      const prev=amount;
      valid=Number.isSafeInteger(n)&&n>=low&&n<=high;
      amount=n;
      box.classList.toggle('invalid',!valid);
      box.classList.toggle('capped',valid&&n===high);
      field.setAttribute('aria-invalid',String(!valid));
      if(valid)field.setAttribute('aria-valuenow',String(n));else field.removeAttribute('aria-valuenow');
      undo.disabled=history.length===0&&valid&&amount===lastOK;
      minus.disabled=valid&&n===low;
      plus.disabled=valid&&n===high;
      for(const coin of coins)coin.title=valid&&n===high?'到上限了，右键减 '+coin.dataset.add:coin.getAttribute('aria-label');
      highlight();
      commit.disabled=!valid;
      const top=valid&&n===high;
      commit.textContent=valid?(top&&allIn?'全下':label)+' '+number(n):label;
      commit.classList.toggle('atLimit',top);
      const extra=n-paid;
      const balance=number(h.stacks[0]-extra);
      commit.title=valid?'再放 '+number(extra)+' · 余 '+balance:'可选总额 '+low+' 到 '+high;
      if(lesson){
        info.textContent=valid?commit.title:'填 '+low+' 至 '+high+' 的整数';
      }else{
        info.textContent=valid?(label==='下注'?'下注后余 '+balance:'加注后余 '+balance):low+' – '+high;
        commit.append(info);
      }
      const text=valid?String(n).padStart(4,'0'):'----';
      digits.forEach((digit,i)=>{
        digit.parentNode.classList.toggle('ghost',valid&&i<4-String(n).length);
        if(digit.textContent===text[i])return;
        digit.textContent=text[i];
        for(const a of digit.getAnimations())a.cancel();
        if(animate&&valid&&$('motion').getAttribute('aria-pressed')==='true'){
          digit.animate([{transform:'translateY('+(prev<n?'74%':'-74%')+')',opacity:.15},{transform:'translateY(0)',opacity:1}],
            {duration:148,easing:'cubic-bezier(.18,.72,.33,1)'});
        }
      });
    }
    field.onfocus=()=>field.select();
    field.onclick=()=>{if(!valid)field.select()};
    field.oninput=()=>{
      selected=null;
      const raw=field.value.normalize('NFKC').trim();
      update(/^[0-9]+$/.test(raw)?Number(raw):NaN,false);
      onAdjust?.();
    };
    field.onblur=()=>{
      if(valid){accept(amount);field.value=String(amount)}
    };
    field.onkeydown=e=>{
      const keys={ArrowUp:1,ArrowDown:-1,PageUp:10,PageDown:-10};
      if(e.key in keys){
        step(keys[e.key]*(e.shiftKey?10:1));field.select();
      }else if(e.key==='Enter'&&!e.isComposing){
        if(valid)field.blur();else field.select();
      }else if(e.key==='Escape'){
        move(lastOK,false);field.blur();
      }else return;
      e.preventDefault();e.stopPropagation();
    };
    let roll=0,lastWheel=0;
    well.addEventListener('wheel',e=>{
      if(e.ctrlKey||e.metaKey)return;
      const delta=e.deltaY||e.deltaX;
      if(!delta)return;
      e.preventDefault();
      if(e.timeStamp-lastWheel>180||delta*roll<0)roll=0;
      lastWheel=e.timeStamp;
      roll+=delta*(e.deltaMode===0?1:36);
      if(Math.abs(roll)<32)return;
      step(-Math.sign(roll)*(e.shiftKey?10:1));
      roll=0;
    },{passive:false});
    commit.onclick=()=>{if(valid)submit(amount)};
    // The quick picks show final totals, never additional chips.
    if(!lesson){
      const sums=[low,clamp(current+Math.round(whole/2)),clamp(current+whole),high];
      presets.forEach((b,i)=>put(b,'small',number(sums[i])));
    }
    field.value=String(amount);update(amount,false);
  }
  return {mount};
})();
