"""Heads-up no-limit, 5/10. Only the dealer holds the full state."""
from collections import Counter, namedtuple
from random import SystemRandom

rng = SystemRandom()
RANK = "23456789TJQKA"
DECK = tuple(r + s for s in "shdc" for r in RANK)
NAMES = ("高牌", "一对", "两对", "三条", "顺子", "同花", "葫芦", "四条", "同花顺")
STREET = ("翻牌前", "翻牌", "转牌", "河牌")
MODES = {"easy":"新手", "mid":"熟手", "hard":"高手", "ai":"模型"}
SUITS = str.maketrans("shdc","♠♥♦♣")

# The same seat, with progressively more attention to the other side.
Skill = namedtuple("Skill","samples streets evidence memory read button probe value chase")
SKILLS = {
    "easy": Skill( 88, 1, .55,  6, .52, .28, .070, .64, .19),
    "mid":  Skill(200, 2, .76, 11, .74, .35, .100, .72, .12),
    "hard": Skill(650, 4, 1.0, 16, 1.0, .42, .140, .80, .03),
}

def skill(mode):
    # Full model play gets the full picture, but no limits on its decisions.
    return SKILLS.get(mode,SKILLS["hard"])

def pretty(cards):
    return " ".join(c.translate(SUITS).replace("T","10") for c in cards)

def straight(values):
    run = prev = 0
    for v in sorted(set(values) | ({1} if 14 in values else set()), reverse=True):
        run = run+1 if prev == v+1 else 1
        if run == 5:
            return v+4
        prev = v
    return 0

def score(cards):
    values = [RANK.index(c[0])+2 for c in cards]
    freq = Counter(values)
    high = sorted(freq, reverse=True)
    suits = Counter(c[1] for c in cards)
    flush = next((s for s,n in suits.items() if n>=5), None)
    if flush:
        suited = sorted([v for v,c in zip(values,cards) if c[1]==flush],reverse=True)
        if top := straight(suited):
            return 8, top
        return 5, *suited[:5]  # with <=7 cards no boat or quads can coexist
    if quads := [r for r in high if freq[r]==4]:
        return 7, quads[0], next(r for r in high if r not in quads)
    trips = [r for r in high if freq[r]==3]
    pairs = [r for r in high if freq[r]>=2]
    if trips and len(pairs)>1:
        return 6, trips[0], next(r for r in pairs if r!=trips[0])
    if top := straight(values):
        return 4, top
    if trips:
        return 3, trips[0], *[r for r in high if r!=trips[0]][:2]
    if len(pairs)>=2:
        return 2, *pairs[:2], next(r for r in high if r not in pairs[:2])
    if pairs:
        return 1, pairs[0], *[r for r in high if r!=pairs[0]][:3]
    return 0, *high[:5]

# Copy these fields before a move: a call can deal another street or end the hand.
# The learner never needs a seat's cards, the dealer's deck or a reference to Hand.
PublicTurn=namedtuple("PublicTurn","actor street board button bets pot cap")


class Hand:
    def public_turn(self):
        cap=min(s+b for s,b in zip(self.stack,self.bet))
        return PublicTurn(self.turn,self.street,tuple(self.board),self.btn,tuple(self.bet),self.pot,cap)

    def __init__(self, stacks, button, mode, num):
        self.mode, self.num, self.btn = mode, num, button
        self.names = ["玩家", "对手"]
        self.opening = tuple(stacks)
        self.invested = [0,0]
        self.stack = list(stacks)
        self.bet = [0,0]
        self.pot = self.street = 0
        self.result = self.show = ""
        self.history, self.board = [], []
        self.deck = rng.sample(DECK,52)
        self.holes = [[self.deck.pop(),self.deck.pop()] for _ in range(2)]
        self.turn, self.acted, self.step = button, set(), 10
        for i,blind in [(button,5),(1-button,10)]:
            self.pay(i,min(blind,min(stacks)))
        self.log(f"{self.names[button]} 小盲 {self.bet[button]}　·　{self.names[1-button]} 大盲 {self.bet[1-button]}")
        self.advance()

    def log(self,message):
        self.history.append(message)

    def pay(self,i,amount):
        self.invested[i] += amount
        self.bet[i] += amount
        self.stack[i] -= amount
        self.pot += amount

    def legal(self):
        if self.result:
            return {}
        i,j = self.turn,1-self.turn
        due = self.bet[j]-self.bet[i]
        acts = {"fold":0,"call":due} if due else {"check":0}
        cap = min(self.stack[k]+self.bet[k] for k in range(2))
        if cap>self.bet[j]:
            acts["raise"] = [min(cap,self.bet[j]+self.step),cap]
        return acts

    def act(self,action,total=0):
        options = self.legal()
        if action not in options:
            raise ValueError("这一步不能这样出牌")
        i,j = self.turn,1-self.turn
        name = self.names[i]
        if action=="fold":
            self.log(name+" 弃牌")
            self.finish(j,False)
            return
        if action=="raise":
            lo,hi = options[action]
            if type(total)!=int or not lo<=total<=hi:
                raise ValueError("下注额不在允许范围")
            self.step = total-self.bet[j]
            self.acted.clear()
            self.pay(i,total-self.bet[i])
            label = ("加到 " if self.bet[j] else "下注 ")+str(total)
        else:
            self.pay(i,options[action])
            label = "跟注 "+str(options[action]) if action=="call" else "过牌"
        self.log(name+" "+label+(" · 全下" if not self.stack[i] else ""))
        self.acted.add(i)
        self.turn = j
        self.advance()

    def advance(self):
        while self.bet[0]==self.bet[1] and (len(self.acted)==2 or min(self.stack)==0):
            if self.street==3:
                scores = [score(h+self.board) for h in self.holes]
                self.show = [NAMES[s[0]] for s in scores]
                self.log("摊牌　"+"　·　".join(self.names[k]+" "+pretty(h)+" "+self.show[k] for k,h in enumerate(self.holes)))
                self.finish(None if scores[0]==scores[1] else int(scores[1]>scores[0]),True)
                return
            self.street += 1
            self.deck.pop()
            self.board += [self.deck.pop() for _ in range(3 if self.street==1 else 1)]
            self.log(STREET[self.street]+"　"+pretty(self.board))
            self.turn, self.step = 1-self.btn, 10
            self.acted.clear()
            self.bet = [0,0]

    def finish(self,winner,showdown):
        if winner is None:
            for i in range(2):
                self.stack[i] += self.pot//2
            self.result = "平分底池 · 各 "+str(self.pot//2)
        else:
            self.stack[winner] += self.pot
            self.result = self.names[winner]+" 赢得底池 "+str(self.pot)
            if showdown:
                self.result += " · "+self.show[winner]
        self.turn = None
        self.bet = [0,0]
        self.log(self.result)

    def view(self,seat):
        return dict(num=self.num,mode=self.mode,names=self.names,button=self.btn,
            stacks=list(self.stack),bets=list(self.bet),pot=self.pot,street=STREET[self.street],
            board=list(self.board),history=list(self.history),turn=self.turn,result=self.result,
            holes=[list(h) if seat==k or self.show else [] for k,h in enumerate(self.holes)],
            legal=self.legal() if self.turn==seat else {},show=self.show)

def key_spot(view):
    """Timing must not tell the other player whether we have a good hand."""
    due = view["legal"].get("call",0)
    pot = view["pot"]
    if due and "raise" not in view["legal"]:
        return "面对全下"
    if due >= 80 or (due >= 40 and due*2 >= pot):
        return "面对大注"
    if len(view["board"]) == 5 and (due >= 20 or pot >= 100):
        return "河牌的决定"
    if len(view["board"]) >= 4 and pot >= 220:
        return "大底池"
    return ""

class Choice(tuple):
    """Still unpacks as (action, total) for the dealer and the offline lesson."""
    def __new__(cls, action, total, basis, intent=""):
        move = super().__new__(cls, (action, total))
        move.basis = basis
        move.intent = intent
        return move

def potential(pair,board):
    """A rough strength/draw class at the time of a public action, not at showdown."""
    ranks=[RANK.index(c[0])+2 for c in pair]
    hi,lo=max(ranks),min(ranks)
    if not board:
        if hi==lo:return min(1,.58+hi*.034)
        return min(.96,.045*(hi+lo-5)+.08*(hi-lo<=2)+.07*(pair[0][1]==pair[1][1]))
    cards=list(board)+list(pair)
    made=score(cards)
    top=max(RANK.index(c[0])+2 for c in board)
    if len(board)==5 and made==score(board):return .25
    if made[0]==0:
        value=.18 if hi==14 else .08
    elif made[0]==1:
        value=(.78 if made[1]>=top else .47) if made[1] in ranks else .20
    elif made[0]==2:
        value=.84 if any(r in made[1:3] for r in ranks) else .24
    elif made[0]==3 and made[1] not in ranks:
        value=.29
    else:
        value=.97
    if len(board)<5 and value<.6:
        # Do not discard plausible draws or mistake a board-only draw for one.
        flush=any(sum(c[1]==p[1] for c in cards)==4 for p in pair)
        shared={RANK.index(c[0])+2 for c in board}
        if 14 in shared:shared.add(1)
        values=shared.union(ranks)
        if 14 in values:values.add(1)
        outs={next(iter(w-values)) for w in RUNS if len(w-values)==1 and w.intersection(values-shared)}
        value=max(value,.62 if flush or len(outs)>1 else .36 if outs else 0)
    return value

RUNS=tuple(set(range(lo,lo+5)) for lo in range(1,11))

def range_weight(pair,line):
    """Soft likelihoods: never rule out a bluff. Bound the leverage of rare draws."""
    weight=1.
    for board,action,size in line:
        if action=="check":continue
        strength=potential(pair,board)
        if action=="call":
            # A call favours made hands and draws, not only the absolute nuts.
            weight*=1+(.58+min(size,1)*.72)*(strength-.48)
        elif action=="raise":
            weight*=1+(1.02+min(size,1)*.65)*(strength-.46)
    return min(4.5,max(.14,weight))

def equity(view,n):
    """Only this seat's visible cards, never the dealer's draw order."""
    cards,board = view["holes"][1],view["board"]
    excluded=set(cards+board)
    unseen=[c for c in DECK if c not in excluded]
    grade=skill(view.get("mode"))
    style=view.get("_style",{})
    # Use only the latest streets the seat is attending to. A check on a new
    # street can therefore put an older bet outside the beginner's focus.
    line=tuple(x for x in style.get("line",())[-grade.streets:] if x[1]!="check")
    trust=grade.evidence
    if line and line[-1][1]=="raise":
        # A rare big bet from a quiet player means more than a routine stab.
        trust*=1-grade.read*style.get("loose",0)
    weights={}
    wins = mass = 0.
    for _ in range(n):
        sample = rng.sample(unseen,7-len(board))
        full = board+sample[2:]
        a,b = score(cards+full),score(sample[:2]+full)
        weight=1.
        if line:
            key=tuple(sorted(sample[:2]))
            if key not in weights:weights[key]=range_weight(key,line)**trust
            weight=weights[key]
        mass+=weight
        wins+=weight*(1 if a>b else .5 if a==b else 0)
    return wins/mass

def advice(view,aggression):
    """A single shared estimate for both the odds and the non-binding suggestion."""
    eq = equity(view,650)
    due = view["legal"].get("call",0)
    move = _choose(dict(view,mode="hard"),aggression,eq)
    return dict(equityPct=round(eq*100,1),pricePct=round(100*due/(view["pot"]+due),1),
                action=move[0],total=move[1],basis=move.basis)

def repertoire(view):
    """Choices this seat considers online. Never change the dealer's betting rules."""
    level=view["mode"]
    legal=dict(view["legal"])
    if level not in ("easy","mid") or "raise" not in legal:return legal
    picked=view["suggestion"]
    due=legal.get("call",0)
    if level=="easy" and due and view.get("spot") and picked["action"]!="raise":
        # A straight choice between getting out and looking him up. A joined
        # reply can still change tack, even where an automatic read wouldn't.
        del legal["raise"]
    else:
        lo,hi=legal["raise"]
        pot=view["pot"]+due
        extra=pot//2 if level=="easy" else pot
        top=max(lo,picked["total"],max(view["bets"])+extra)
        legal["raise"]=[lo,min(hi,top)]
    return legal

def bot(view, aggression=0.3):
    return _choose(view,aggression)

def _choose(view,aggression,eq=None):
    opts, level = view["legal"],view["mode"]
    due = opts.get("call",0)
    stay = ("call" if due else "check",0)
    # A table read can shade the next two decisions, never force a particular play.
    lean = view.get("lean","even")
    caution = {"careful":.09, "curious":-.08, "press":-.04}.get(lean,0)
    pressure = {"careful":-.12, "curious":-.06, "press":.18}.get(lean,0)
    # Describe only the branch actually taken. Never sample again for a reason.
    tone = {"careful":"偏谨慎，", "curious":"偏想跟，", "press":"偏想施压，"}.get(lean,"")
    # No style for the lesson or a bare engine invocation. A visible habit must
    # be possible with both a strong and a weak hand, not a coded card signal.
    style=view.get("_style",{})
    blind=bool(style and not view["board"] and view["button"]==1 and view["bets"]==[10,5])
    open_bet=blind or (bool(view["board"]) and not due)
    company=view.get("company") or {}
    mood=company.get("mode","normal")
    # Explicit requests carry weight. A guess about the atmosphere only nudges.
    weight=.28 if company.get("scope")=="hint" else 1.
    gentle=weight if mood=="gentle" else 0
    playful=weight if mood=="playful" else 0
    serious=weight if mood=="serious" else 0

    cheap=due<=max(10,(view["pot"]-due)*.4) and due<view["stacks"][1]
    if playful:
        tone+="小注可以放宽，"
        if cheap:caution-=.085*playful
    if gentle:
        tone+="少给玩家压力，"
        pressure-=.23*gentle
    if serious:
        tone+="按牌和价钱来，"
        if due and not cheap:caution+=.025*serious
    # No mood makes an all-in more attractive for the sake of a joke.
    room_to_play=bool(playful and "raise" in opts and opts["raise"][1]>opts["raise"][0]
                      and cheap and max(view["bets"])<=20 and view["pot"]<=120)
    grade=skill(level)
    strength=grade.read
    if style:
        read=style["caution"]
        if due and read:
            caution+=read*strength
            pressure-=read*strength
            tone+=style["pattern"]+("曾几次见到强牌，收紧些，" if read>0 else "曾几次见到弱牌，多看一眼，")
        if not view["board"] and view["button"]==0 and due and view["bets"][1]==10:
            rate=style["defend"]
            caution-=.08*rate*strength
            if abs(rate)>.15:
                tone+="玩家小盲常开加，放宽些，" if rate>0 else "玩家小盲不常开加，慎重些，"
        if style["curious"] and due and due<=max(10,(view["pot"]-due)*.4) and due<view["stacks"][1]:
            caution-=.075
            tone+="前几手被高牌晃过，小注多看一眼，"

    steal=style.get("steal",0)*strength if open_bet else 0
    # Counterplay is tied to a particular spot, not a global difficulty boost.
    # Include some of the same sizes with both strong and weak cards.
    resist=style.get("resistance",0)*strength if blind else 0
    pass_back=style.get("passBack",0)*strength if not due else 0
    if resist:
        tone+=("最近加到25被反加，换个节奏，" if style.get("changed") else "前几次加到25被反加，少拿小盲试探，")
    if pass_back:
        tone+=("上次玩家也过了，不再等玩家出价，" if style.get("changed") else
               "我先过玩家常跟着过，更愿意先开价，" if pass_back>0 else
               "我先过玩家常下注，偏向先等一等，")
    if abs(steal)>.16:
        tone+="玩家常让过，愿意试探，" if steal>0 else "玩家守得勤，少试探，"
    def opening_amount():
        lo,hi=opts["raise"]
        if room_to_play and rng.random()<.62*playful:
            return min(hi-1,lo+rng.choice([1,3,7]))
        if blind and hi>25 and not (resist and rng.random()<resist):
            return min(hi,max(lo,25))
        return lo
    if eq is None:
        eq = equity(view,grade.samples)
    easy,hard=level=="easy",level=="hard"
    scheme=style.get("scheme","") if not easy and not gentle else ""
    price = due/(view["pot"]+due)
    street=len(view["board"])
    # Facing a bet after deliberately yielding the lead. Don't confuse a
    # second raise, or a free check in position, with the original invitation.
    sprung=style.get("invited",False) and due and not easy and not gentle
    if sprung:
        caution-=.035*strength
        tone+="先过后玩家果然开价，"
    margin=0
    if due>10:
        margin=.016 if easy else .03 if not hard else .055+(.4-aggression)*.16
        if hard and street==5:margin*=.55
        if style.get("reraised"):
            margin+=.05*strength
            tone+="玩家又反加，收紧些，"
    feel = tone+("抽样落后" if eq<.4 else "抽样接近五五开" if eq<=.6 else "抽样占优")
    short = due and eq<price+margin+caution
    # Allow curiosity near the line, never a random call with hopeless odds.
    chase=grade.chase*(1-.8*serious)
    if short and (price+margin+caution-eq>.13 or rng.random()>=chase):
        why = "连跟注成本也不值" if eq<price else "够基础赔率，但没过这次的风险门槛"
        return Choice("fold",0,feel+"，"+why)
    # Keep the big blind's option after a limp separate from facing a real raise.
    free=not due or blind
    bar=(.56 if view["board"] else .55) if free else .65
    if scheme=="charge" and free:bar-=.035
    if easy:bar+=.025
    elif level=="mid" and free:bar+=.015
    if sprung:bar-=.025
    if hard and due and not blind and not sprung:
        # Don't constantly reopen the betting with an ordinary one-pair hand.
        bar+=.055 if price>.26 or style.get("reraised") else .025
    value = eq>bar-pressure/2
    if "raise" in opts:
        lo,hi = opts["raise"]
        if room_to_play and not short and not value and rng.random()<.23*playful:
            return Choice("raise",opening_amount(),feel+"，拿小注试探一下")
        if blind and not value and hi>=40:
            probe=grade.button+.33*steal+pressure-.43*resist
            if scheme=="charge":probe*=.52
            if rng.random()<max(.02,probe):
                return Choice("raise",opening_amount(),feel+"，小盲试着拿一次盲注")
        # Trap only when a check actually gives him a chance to bet.
        if scheme=="trap" and street in (3,4) and not due and view["button"]==0 and eq>.72 and rng.random()<.66:
            return Choice("check",0,feel+"，留一次先下注的机会给玩家","trap")
        if style and not due and street==3 and eq>.80 and value:
            # A check in first position can invite a bet. In position it ends the street.
            invite=min(.69,max(.04,(.33 if lean=="even" else .16)*strength-.49*pass_back))
            if hard and style.get("changed"):invite=.04
            if view["button"]==0 and rng.random()<invite:
                return Choice("check",0,feel+"，翻牌顺，先过看玩家开不开价")
        # A cheap, selective probe. Never force a bluff when short or facing a bet.
        in_position=bool(street and view["button"]==1)
        room=hi-max(view["bets"])
        risk_ok=room>=max(30,view["pot"]*1.25) and hi>lo
        bluff_rate=grade.probe+.21*steal+.09*pass_back
        if in_position:bluff_rate+=.10*strength
        if not street:bluff_rate=.13*strength if style else 0
        if scheme=="charge":bluff_rate*=.32
        if scheme=="trap" and not in_position:bluff_rate*=.55
        if eq<.24 and street in (3,4):bluff_rate*=.6
        if lean=="press":bluff_rate+=.07
        if lean=="careful":bluff_rate-=.07
        setup=scheme=="probe" and street>0 and (in_position or pass_back>0 or street==3)
        if setup:bluff_rate+=.28 if in_position else .20
        bluff=not due and risk_ok and eq<min(bar,.50) and not value and rng.random()<bluff_rate*(1-.92*gentle)
        value_bet=grade.value+pressure+.10*serious
        if sprung:value_bet+=.22
        if style and eq>.80 and not gentle:value_bet+=.12
        if scheme=="charge":value_bet+=.16
        if pass_back:
            value_bet=min(.96,max(.05,value_bet+.26*pass_back))
        if bluff or (value and rng.random()<value_bet):
            if easy:
                # An exploitable tell, not a code: overlap even at the extremes.
                sizes=(.42,.56,.70) if eq>.78 else (.25,.42,.56)
            elif hard:
                # Polarise larger bets: sometimes very strong, sometimes air.
                sizes=(.46,.72,1.) if eq>.78 or bluff else (.36,.46,.72)
            else:
                sizes=(.42,.55,.70)
            if not street:sizes=(.55,.75,.9) if not easy else (.40,.55,.75)
            size = int((view["pot"]+due)*rng.choice(sizes))
            if gentle==1:
                size=min(size,max(10,(view["pot"]+due)//3))
            elif gentle:
                size=min(size,max(10,(view["pot"]+due)//2))
            if gentle==1 and (due or lo==hi):
                return Choice(*stay,feel+"，这次不再加压")
            amount=opening_amount() if blind else min(hi,max(lo,max(view["bets"])+size))
            if sprung and value:
                return Choice("raise",amount,feel+"，等到了玩家的下注，反加")
            if bluff and setup:
                return Choice("raise",amount,feel+"，趁玩家可能信这次开价，拿小底池试探","probe")
            if value and scheme=="charge":
                return Choice("raise",amount,feel+"，玩家愿意跟，有牌就主动收一注","charge")
            return Choice("raise",amount,feel+("，这次选了诈唬" if bluff else "，达到主动加码的门槛"))
    if short:
        why = "没过跟注门槛，这次破例跟了"
    elif due:
        why = "达到跟注门槛" if eq>=price else "放宽了门槛，按基础赔率本来不够跟"
    else:
        why = "不用补筹码"
    if "raise" in opts:
        why += "，达到加码门槛但这次没加" if value else "，没到加码门槛"
    return Choice(*stay,feel+"，"+why)
