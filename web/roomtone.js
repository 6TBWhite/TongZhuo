"use strict";
// Table sounds and small movements follow public events, never card strength.
const roomTone=(()=>{
  const by=id=>document.getElementById(id),sound=by('sounds');
  const moving=()=>by('motion').getAttribute('aria-pressed')==='true'&&!document.hidden;
  let last,touch;
  // A few long pauses have a single small staggered tap. Never move a bet or a face-up card.
  function fidget(h){
    clearTimeout(touch);
    if(h.turn!==1||!moving()||Math.random()>.54)return;
    touch=setTimeout(()=>{
      if(!moving()||state.resting||writing()||document.querySelector('dialog[open]'))return;
      const stack=document.querySelector('#opp .stake:not(.readout) .counter:last-child');
      const target=stack||document.querySelector('#opp .card.back:last-child');
      if(!target)return;
      target.animate([{translate:'0 0'},{translate:'2px -2px',offset:.4},{translate:'0 0'}],
        {duration:stack?380:580,easing:'ease-in-out'});
    },1000+Math.random()*760);
  }
  // Procedural paper and chip transients, created only after the user enables sound.
  let ctx,noise,on=false;
  function tick(paper,delay=0,soft=1){
    if(!on||document.hidden||document.querySelector('dialog[open]')||!ctx||ctx.state!=='running')return;
    const source=ctx.createBufferSource(),gain=ctx.createGain(),filter=ctx.createBiquadFilter();
    const t=ctx.currentTime+delay,d=paper ? .102 : .041;
    source.buffer=noise;source.playbackRate.value=.88+Math.random()*.24;
    filter.type='bandpass';filter.frequency.value=(paper?2700:3900)*(1+Math.random()*.12);
    filter.Q.value=paper ? .7 : 2.8;
    gain.gain.setValueAtTime(0,t);
    gain.gain.linearRampToValueAtTime((paper ? .046 : .125)*soft,t+(paper ? .023 : .001));
    gain.gain.exponentialRampToValueAtTime(.0001,t+d);
    source.connect(filter).connect(gain).connect(ctx.destination);
    source.start(t);source.stop(t+d);
  }
  sound.onclick=async()=>{
    try{
      if(!ctx){
        ctx=new AudioContext();
        noise=ctx.createBuffer(1,Math.round(ctx.sampleRate*.15),ctx.sampleRate);
        const data=noise.getChannelData(0);
        for(let i=0;i<data.length;i++)data[i]=Math.random()*2-1;
      }
      if(on){on=false;await ctx.suspend()}
      else{await ctx.resume();on=true}
    }catch{on=false;sound.querySelector('small').textContent='浏览器未开启声音'}
    sound.setAttribute('aria-pressed',String(on));
  };
  function play(state){
    const h=state.game;
    const now={n:h.num,len:h.history.length,count:h.board.length,pot:h.pot,
      shown:state.shown.filter(Boolean).length,returned:h.holes[1].filter(Boolean).length};
    const old=last;last=now;
    if(state.resting){clearTimeout(touch);return}
    if(!old||old.n!==now.n){
      fidget(h);
      if(now.len===1)for(let i=0;i<4;i++)tick(true,i*.08,.78);
      return;
    }
    if(now.len!==old.len){
      fidget(h);
      if(now.pot>old.pot){tick(false,.08);tick(false,.137,.68)}
      if(now.count>old.count)for(let i=old.count;i<now.count;i++)tick(true,.15+(i-old.count)*.102);
      if(h.result){
        if(h.show)tick(true,.28);
        tick(false,.46,.8);
      }
    }else if(now.shown>old.shown||now.returned>old.returned)tick(true);
  }
  document.addEventListener('visibilitychange',()=>{if(document.hidden)clearTimeout(touch)});
  return {play};
})();
