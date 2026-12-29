"""Heads-up no-limit, 5/10. Only the dealer holds the full state."""
from collections import Counter
from random import SystemRandom

rng = SystemRandom()
RANK = "23456789TJQKA"
DECK = tuple(r + s for s in "shdc" for r in RANK)
NAMES = ("高牌", "一对", "两对", "三条", "顺子", "同花", "葫芦", "四条", "同花顺")
STREET = ("翻牌前", "翻牌", "转牌", "河牌")
MODES = {"easy":"新手", "mid":"熟手", "hard":"高手", "ai":"模型"}
SUITS = str.maketrans("shdc","♠♥♦♣")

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

class Hand:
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
    def __new__(cls, action, total, basis):
        move = super().__new__(cls, (action, total))
        move.basis = basis
        return move

def equity(view,n):
    """Only this seat's visible cards, never the dealer's draw order."""
    cards,board = view["holes"][1],view["board"]
    unseen = list(set(DECK)-set(cards+board))
    wins = 0
    for _ in range(n):
        sample = rng.sample(unseen,7-len(board))
        full = board+sample[2:]
        a,b = score(cards+full),score(sample[:2]+full)
        wins += 1 if a>b else .5 if a==b else 0
    return wins/n

def bot(view, aggression=0.3):
    opts, level = view["legal"],view["mode"]
    due = opts.get("call",0)
    stay = ("call" if due else "check",0)
    # A table read can shade the next two decisions, never force a particular play.
    lean = view.get("lean","even")
    caution = {"careful":.09, "curious":-.08, "press":-.04}.get(lean,0)
    pressure = {"careful":-.12, "curious":-.06, "press":.18}.get(lean,0)
    # Describe only the branch actually taken. Never sample again for a reason.
    tone = {"careful":"偏谨慎，", "curious":"偏想跟，", "press":"偏想施压，"}.get(lean,"")
    if level=="easy":
        small = due<=view["pot"]*.45
        feel = "新手不估牌力，"+tone
        if due and rng.random()<(.09 if small else .32)+caution:
            return Choice("fold",0,feel+("小注也偶尔放掉" if small else "要补的相对底池较多，随机放掉"))
        if "raise" in opts and rng.random()<.13+pressure:
            return Choice("raise",opts["raise"][0],feel+"随机用最小额度试探")
        return Choice(*stay,feel+("这次随注，不加码" if due else "不用补，没选试探"))
    eq = equity(view,160 if level=="mid" else 650)
    hard = level=="hard"
    price = due/(view["pot"]+due)
    margin = (.055 + (.4-aggression)*.16 if hard else .03) if due>10 else 0
    feel = tone+("抽样落后" if eq<.4 else "抽样接近五五开" if eq<=.6 else "抽样占优")
    short = due and eq<price+margin+caution
    if short and rng.random()>(.035 if hard else .17):
        why = "连跟注成本也不值" if eq<price else "够基础赔率，但没过这次的风险门槛"
        return Choice("fold",0,feel+"，"+why)
    bluff = hard and not due and rng.random()<.115 and eq<.4
    value = eq>(.60 if not due else .67)-pressure/2
    if "raise" in opts and (bluff or (value and rng.random()<(.8 if hard else .48)+pressure)):
        lo,hi = opts["raise"]
        size = int((view["pot"]+due)*rng.choice([.48,.66,.8] if hard else [.5]))
        return Choice("raise",min(hi,max(lo,max(view["bets"])+size)),
                      feel+("，这次选了诈唬" if bluff else "，达到主动加码的门槛"))
    if short:
        why = "没过跟注门槛，这次破例跟了"
    elif due:
        why = "达到跟注门槛" if eq>=price else "放宽了门槛，按基础赔率本来不够跟"
    else:
        why = "不用补筹码"
    if "raise" in opts:
        why += "，达到加码门槛但这次没加" if value else "，没到加码门槛"
    return Choice(*stay,feel+"，"+why)
