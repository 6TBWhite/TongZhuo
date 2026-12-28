"""Practice uses the regular dealer, but never touches the live room, chat or log."""
from copy import deepcopy
from itertools import combinations
from threading import Lock
import poker

def best(cards):
    five=max(combinations(cards,5),key=poker.score)
    return sorted(five,key=lambda c:poker.RANK.index(c[0]),reverse=True)

class Lesson:
    def __init__(self):
        self.lock=Lock()
        self.seq=0
        self.hand=None
        self.undo=[]

    def begin(self,free):
        self.free=free
        self.undo=[]
        self.hand=h=poker.Hand([1000,1000],int(free),"easy",1)
        if free:
            # A limp guarantees the learner gets a first decision as big blind.
            h.act("call")
        else:
            h.holes=[["Kh","Qh"],["7s","7d"]]
            runout=["Ac","Ks","7h","2c","3s","8h","6d","4h"]
            h.deck=[c for c in poker.DECK if c not in runout+h.holes[0]+h.holes[1]]+runout[::-1]

    def respond(self,h):
        while h.turn==1:
            opts=h.legal()
            if self.free:
                action,total=poker.bot(h.view(1))
            elif "call" in opts:
                action,total="call",0
            elif h.street==2 and not h.acted and "raise" in opts:
                lo,hi=opts["raise"]
                action,total="raise",min(hi,max(lo,h.pot//2))
            else:
                action,total="check",0
            h.act(action,total)

    def command(self,body):
        with self.lock:
            op=body["op"]
            if op in ("guided","free"):
                self.begin(op=="free")
            elif self.hand is None or body.get("version")!=self.seq:
                raise ValueError("练习牌已变，请重新开一手。")
            elif op=="undo" and self.undo:
                self.hand=self.undo.pop()
            elif op=="act" and self.hand.turn==0:
                h=deepcopy(self.hand)
                h.act(body["action"],body.get("total",0))
                self.respond(h)
                self.undo.append(self.hand)
                self.hand=h
            else:
                raise ValueError("这一步不能这样出牌。")
            self.seq+=1
            h=self.hand
            out=h.view(0)
            start=len(self.undo[-1].history) if self.undo else 1
            out.update(version=self.seq,free=self.free,undo=bool(self.undo),
                       events=h.history[start:])
            if h.board and not h.result:
                out["made"]=poker.NAMES[poker.score(h.holes[0]+h.board)[0]]
            if h.show:
                out["best"]=[best(cards+h.board) for cards in h.holes]
                a,b=[poker.score(cards) for cards in out["best"]]
                if a==b:
                    out["why"]="最好的五张一样大，平分。"
                elif a[0]!=b[0]:
                    out["why"]=poker.NAMES[max(a,b)[0]]+"大过"+poker.NAMES[min(a,b)[0]]+"。"
                else:
                    x,y=next((x,y) for x,y in zip(max(a,b),min(a,b)) if x!=y)
                    rank=lambda n:poker.RANK[n-2].replace("T","10")
                    out["why"]=f"都是{h.show[0]}，按牌型依次比，分出高下的是 {rank(x)} 对 {rank(y)}。"
            return out
