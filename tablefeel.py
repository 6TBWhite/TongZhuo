"""One seat's short memory. Input is bets, shared cards and explicitly public reveals, never a Hand."""
from collections import deque
from dataclasses import dataclass, field
import poker


@dataclass
class Round:
    num: int
    bets: dict = field(default_factory=dict)   # (street, size) -> board at that instant
    replies: dict = field(default_factory=dict)  # response to our open, one per street
    answers: dict = field(default_factory=dict)  # public response to a particular move of ours
    steps: dict = field(default_factory=dict)    # exact replay position of a public bet
    button_raise: bool | None = None
    net: int = 0   # seat 0's settled change
    shown: dict = field(default_factory=dict)  # made strength at each observed bet
    got_through: tuple | None = None
    line: dict = field(default_factory=dict)     # last voluntary seat-0 action per street
    our_opens: int = 0
    response: str = ""
    scheme: str = ""                           # plan carried into this hand
    until: int = 0
    proposed: str = ""                         # private, only after an actual play
    attempted: str = ""
    invited: int | None = None   # street where a check of ours got a bet
    reraised: int | None = None  # opponent raised again, not an opening bet


def strength(board, cards):
    """Coarse *made* strength, not intent. Never grade a flop by the river."""
    ranks=sorted((poker.RANK.index(c[0]) for c in cards),reverse=True)
    if not board:
        big,small=ranks
        if (big==small and big>=7) or (big==12 and small>=10):
            return 1
        if big<=7 and big-small>=4 and cards[0][1]!=cards[1][1]:
            return -1
        return 0
    made=poker.score(list(board)+list(cards))
    # A shared straight, flush, trips, etc. says little about the hand behind a bet.
    if len(board)==5 and made==poker.score(board):
        return 0
    if made[0]==0:
        return -1
    if made[0]==1:
        top=max(poker.RANK.index(c[0]) for c in board)
        return int(made[1]-2 in ranks and made[1]-2>=top)
    # Do not credit two pair/trips already on the table or just a kicker.
    if made[0] in (2,3,6,7):
        used=made[1:3] if made[0] in (2,6) else made[1:2]
        if not any(r+2 in used for r in ranks):
            return 0
    return 1


def frequency(pairs):
    """Condition on actual opportunities. Small/old samples pull toward neutral."""
    if len(pairs)<3:
        return 0
    mass=sum(weight for weight,_ in pairs)
    signal=sum(weight*(1 if value else -1) for weight,value in pairs)
    return signal/(mass+2)


def responses(rows, cue):
    """The last few actual opportunities, not the last few hands or guesses about motives."""
    samples=[(r.num,w,*r.answers[cue]) for r,w in rows if cue in r.answers][:4]
    if len(samples)<2:
        return 0,None
    # A check behind and a bet are opposite responses. Against 25 we only
    # learn a new warning when the response is a re-raise, not an ordinary call.
    positive="raise" if cue=="button25" else "check"
    mass=sum(w for _,w,_,_ in samples)
    bias=sum(w if a==positive else -w for _,w,a,_ in samples)/(1+mass)
    if abs(bias)<.30 or (cue=="button25" and bias<0):
        return 0,None
    hits=[(num,step) for num,_,a,step in samples if (a==positive)==(bias>0)]
    if len(hits)<2:
        return 0,None
    label=("对手小盲加到 25，玩家反加" if cue=="button25" else
           "翻牌对手先过，玩家也过牌" if bias>0 else "翻牌对手先过，玩家下注")
    return bias,dict(label=label,links=hits[:3])


class TableFeel:
    def __init__(self,prior=()):
        self.past=deque(prior,maxlen=16)
        self.live=None

    def start(self,num,level="mid"):
        self.level=level
        self.live=Round(num)
        self.facing=self.opened=self.watching=None
        self.our_price=False
        self.probing=False
        self._prepare(num)

    def _prepare(self,num):
        # A proposal is for future hands, not a command to play the next card.
        # Count distinct hands, so a single bet/call sequence can't create a read.
        if not self.past or self.level=="easy":return
        last=self.past[-1]
        recent=list(self.past)[-7:]
        responses=[r.response for r in recent if r.response][-3:]
        plan=last.proposed
        if plan=="reset":return
        # Count comparable opportunities, not unrelated hands in between.
        passes=[r.answers["flopPass"][0] for r in recent if "flopPass" in r.answers]
        if self.level in ("hard","ai"):
            if self.changed("flopPass") and (plan or last.scheme)=="trap":return
            if self.changed("button25") and (plan or last.scheme)=="probe":return
        if not plan:
            if last.attempted:return
            if last.scheme and last.until>=num:
                if last.scheme=="probe" and last.response in ("call","raise"):return
                if last.scheme=="charge" and last.response=="fold":return
                self.live.scheme,self.live.until=last.scheme,last.until
                return
            if last.scheme:return
            if last.response and responses[-2:]==["fold","fold"]:
                plan="probe"
            elif last.response and responses[-2:]==["call","call"]:
                plan="charge"
            elif passes[-3:].count("raise")>=2 and not (
                    self.level in ("hard","ai") and self.changed("flopPass")):
                plan="trap"
            elif len(recent)>=3 and all(not r.our_opens and 1 in r.line for r in recent[-3:]):
                plan="probe"
        if plan:
            self.live.scheme,self.live.until=plan,num+3

    def changed(self,cue):
        # One contrary action is meaningful *after* two matching responses.
        # Only the next couple of opportunities are affected; not a permanent read.
        acts=[r.answers[cue][0] for r in list(self.past)[-8:] if cue in r.answers]
        if len(acts)<3:return False
        if cue=="flopPass":
            return acts[-1]=="check" and acts[-4:-1].count("raise")>=2
        return acts[-1]=="raise" and acts[-4:-1].count("fold")>=2

    def propose(self,plan):
        if plan in ("probe","charge","trap","reset"):
            self.live.proposed=plan

    def played(self,spot,action,total,step=None,intent=""):
        """Called once, *after* a validated move, with the public pre-action snapshot."""
        actor,street,board,button,bets,pot,cap=spot
        first=(actor==button and bets[actor]==5 and max(bets)==10) if street==0 else not max(bets)
        r=self.live
        if actor==0:
            if action!="fold":self.probing=False
            if self.our_price:
                r.response=action
            self.our_price=False
            if action!="fold":
                # Always use the board as it was THEN, never a future card.
                due=max(bets)-bets[0]
                if not (street==0 and first and action=="call"):
                    size=(total-max(bets))/(pot+due) if action=="raise" else due/max(1,pot-due)
                    r.line[street]=(board,action,min(size,2.0))
            if self.watching:
                r.answers[self.watching]=(action,step)
                if self.watching=="flopPass" and action=="raise":r.invited=street
            if action=="raise" and bets[1]>(0 if street else 10):
                r.reraised=street
            self.watching=None
            if first and street==0 and cap>10:
                r.button_raise=action=="raise"
            if self.opened is not None:
                r.replies[self.opened]=action
            self.facing=None
            if action=="raise" and total<cap:
                size=("反加" if not first else
                      "最小注" if total-max(bets)==10 else
                      "小注" if total-max(bets)<=pot*.45 else
                      "大注" if total-max(bets)>=pot*.85 else "中注")
                self.facing=(street,size)
                r.bets[self.facing]=board
                if step is not None:
                    r.steps[self.facing]=step
            self.opened=None
        else:
            self.probing=action=="raise" and intent=="probe" and r.scheme=="probe"
            self.our_price=action=="raise" and total<cap
            if action=="raise":r.our_opens+=1
            if intent and intent==r.scheme:r.attempted=intent
            self.watching=None
            if street==0 and first and action=="raise" and total==25 and cap>=40:
                self.watching="button25"
            elif street==1 and first and button==0 and action=="check":
                self.watching="flopPass"
            if action=="fold" and self.facing:
                r.got_through=self.facing
            self.facing=None
            self.opened=street if first and action=="raise" and total<cap else None

    def finish(self,net,public_cards):
        r=self.live
        if self.past and self.past[-1] is r:
            return
        r.net=net
        self.past.append(r)
        self.reveal(public_cards)

    def reveal(self,cards):
        r=self.live
        if len(cards)==2 and all(cards) and self.past and self.past[-1] is r:
            # Split reveals update a single example rather than creating extra samples.
            r.shown={key:strength(board,cards) for key,board in r.bets.items()}

    def read(self,spot,agreement=None,level=None):
        mode=(agreement or {}).get("mode","normal")
        level=level or self.level
        grade=poker.skill(level)
        advanced=level in ("hard","ai")
        actor,street,_,button,bets,pot,cap=spot
        # Generate detached snapshots. An old prompt must not change on a later reveal.
        notes=[]
        style=dict(caution=0,steal=0,defend=0,curious=False)
        rows=[(r,.87**max(0,self.live.num-r.num-1)) for r in reversed(self.past)
              if self.live.num-r.num<=grade.memory]
        if actor==1 and bets[0]>bets[1]:
            style["reraised"]=self.live.reraised==street
            style["invited"]=(self.live.invited==street and not bets[1] and
                              (self.live.attempted=="trap" or self.live.scheme=="trap"))
            bets_seen=[(w,r.line[street][1]=="raise") for r,w in rows if street in r.line]
            if street and len(bets_seen)>=3:
                # Loosen the guessed range against frequent bettors, especially
                # if they often bet when we pass. Never infer an unseen hole card.
                rate=sum(w for w,bet in bets_seen if bet)/sum(w for w,_ in bets_seen)
                style["loose"]=min(.50,max(-.28,(rate-.4)*.85))
        # Keep blind defence separate from responses to an opening bet after the flop.
        blind=street==0
        facing=[(w,reply=="fold") for r,w in rows for s,reply in r.replies.items()
                if (s==0)==blind]
        style["steal"]=frequency(facing)
        if len(facing)>=3:
            notes.append(("我从小盲开加" if blind else "翻牌后我先下注")+
                         f"玩家应对{len(facing)}次，弃了{sum(x for _,x in facing)}次")
        if blind:
            entries=[(w,r.button_raise) for r,w in rows if r.button_raise is not None]
            style["defend"]=frequency(entries)
            if len(entries)>=3:
                notes.append(f"玩家小盲首动{len(entries)}次，加了{sum(x for _,x in entries)}次")
        # Same situation for the next decision. No equity/hidden cards decide
        # whether a replay link exists, even when the model chooses another line.
        if actor==1 and blind and button==1 and bets==(10,5) and cap>=40:
            style["resistance"],echo=responses(rows,"button25")
            if advanced and self.changed("button25"):
                style["resistance"]=max(.64,style["resistance"])
                style["changed"]=True
                notes.append("前几次我加到25玩家弃牌，最近一次却反加。换个开价，先别偷。")
        elif actor==1 and street==1 and button==0 and bets==(0,0):
            style["passBack"],echo=responses(rows,"flopPass")
            if advanced and self.changed("flopPass"):
                style["passBack"]=.35
                style["changed"]=True
                notes.append("玩家本来爱在我过牌后下注，最近一次却跟着过了。有好牌不妨自己开价。")
        else:
            echo=None
        if echo:
            style["echo"]=echo
            hands="、".join(str(num) for num,_ in echo["links"])
            notes.append("第"+hands+"手："+echo["label"]+"。可以换个节奏，也可能只是巧合。")
        # Same street AND same kind of bet. Unknown/one-card hands are not negative examples.
        keys=dict.fromkeys(k for r,_ in rows for k in r.shown if k[0]==street)
        if self.facing:
            keys=[self.facing]
        for key in keys:
            examples=[(w,r.shown[key]) for r,w in rows if key in r.shown]
            high=sum(v==1 for _,v in examples)
            low=sum(v==-1 for _,v in examples)
            if max(high,low)<2:
                continue
            signal=sum(w*v for w,v in examples)
            adjustment=.22*signal/(2+sum(w for w,_ in examples))
            if abs(adjustment)<.025 or (high if adjustment>0 else low)<2:
                continue
            name=poker.STREET[key[0]]+key[1]
            strong,weak=("大对子或AQ以上","低散牌") if blind else ("顶对或更好","高牌")
            notes.append(f"{name}后两张都见到的{len(examples)}手：当时{strong}{high}次、{weak}{low}次")
            if self.facing==key:
                style["caution"]=adjustment
                style["pattern"]=name
                links=[(r.num,r.steps[key]) for r,_ in rows if key in r.steps and
                       r.shown.get(key,0)*adjustment>0][:3]
                if len(links)>=2:
                    style["echo"]=dict(label=f"{name} · 亮牌后看，当时是{strong if adjustment>0 else weak}",links=links)
            if len(notes)>=3:
                break
        prior=[r for r,_ in rows if r is not self.live]
        recent=prior[:3]
        for r in recent:
            if mode!="serious" and r.got_through and r.got_through[0]==3 and r.shown.get(r.got_through)==-1:
                style["curious"]=True
                if (self.facing and r.got_through in r.steps and bets
                        and 0<bets[0]-bets[1]<=max(10,(pot-(bets[0]-bets[1]))*.4)
                        and bets[0]<cap):
                    style.setdefault("echo",dict(label="对手河牌弃牌后，玩家亮出高牌",
                                                 links=[(r.num,r.steps[r.got_through])]))
                notes.append(f"第{r.num}手我河牌弃了，玩家亮出两张只有高牌；近几手遇到小注有点想看，不追大注")
                break
        # Winnings aren't instructions. Only actual play and table agreements count.
        habit="在按钮位偶尔用两倍半大盲试探；翻牌很顺时有时先过，等玩家自己开价。"
        style["line"]=tuple(self.live.line.values())
        scheme=self.live.scheme
        if (scheme and level!="easy" and not self.live.attempted and mode!="gentle"
                and not (style.get("changed") and scheme in ("probe","trap"))):
            style["scheme"]=scheme
            style["until"]=self.live.until
        return dict(tableFeel=dict(习惯=habit,印象=notes),_style=style)
