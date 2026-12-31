"""Last 30 finished hands. Reconstruct from public play, not a copy of the dealer's deck."""
from collections import deque
from threading import Lock
import poker, tablefeel


def frame(h):
    view=h.view(0)
    return {k:view[k] for k in ("street","turn","board","holes","pot","bets","stacks","result","show","button")}


class Tape:
    def __init__(self,h,prior=(),agreement=None):
        self.num=h.num
        # Prior rounds are sealed when the next hand starts. Never reuse the
        # live reader, which has since seen the rest of this hand and later hands.
        self.prior=tuple(prior)
        self.echoes={}
        self.arrangements={0:agreement or {}}
        self.opening=h.opening
        self.frames=[dict(frame(h),line=h.history[0],kind="deal")]
        self.actions={}
        self.basis={}

    def remember(self,agreement):
        # No transcript or later requests in an earlier alternative line.
        if agreement!=next(reversed(self.arrangements.values())):
            self.arrangements[len(self.frames)-1]=agreement

    def agreed_at(self,index):
        return next(v.copy() for k,v in reversed(self.arrangements.items()) if k<=index)

    def act(self,h,start,actor,action,total,basis,echo=None):
        index=len(self.frames)
        self.actions[index]=(action,total)
        if actor==1 and echo:
            self.echoes[index]=echo
        if actor==1 and basis:
            self.basis[index]=basis
        self.frames.append(dict(frame(h),line=h.history[start],actor=actor,kind="play",
                                at=self.frames[-1]["street"]))
        return index

    def words(self,who,line,shown,visible):
        f=self.frames[-1]
        if shown:
            line=(line+" · " if line else "")+"亮牌 "+poker.pretty(shown)
        holes=[f["holes"][0],list(visible) if visible else f["holes"][1]]
        self.frames.append(dict(f,kind="talk",line=who+"："+line,actor=None,holes=holes))

    def get(self,index):
        if type(index)!=int or not 0<=index<len(self.frames):
            raise ValueError("这一步已不在牌谱里。")
        return self.frames[index]

    def recall(self,index):
        step=self.get(index)
        if step.get("actor")!=1:
            raise ValueError("请选择对手实际出牌的那一步。")
        before=self.frames[index-1]
        # Explicit allowlist. Even after a showdown, don't use seat zero's hole cards as hindsight.
        note=dict(hand=self.num,street=before["street"],board=before["board"],pot=before["pot"],
                    bets=before["bets"],move=step["line"],basis=self.basis.get(index),
                    justBefore=[f["line"] for f in self.frames[max(0,index-3):index] if f["kind"]!="talk"])
        if echo:=self.echoes.get(index):
            note["similar"]=dict(scene=echo["label"],hands=[n for n,_ in echo["links"]])
        return note

    def branch(self,index,mode):
        anchor=self.get(index)
        if anchor["turn"]!=0 or anchor["result"]:
            raise ValueError("从当时轮到你的那一步再试。")
        # Only fixed cards: the player's two, publicly turned cards on the other
        # side and the board already on the felt at the selected step.
        me=anchor["holes"][0][:]
        board=anchor["board"]
        other=self.frames[-1]["holes"][1] or [None,None]
        known=set(me+board+[c for c in other if c])
        deck=poker.rng.sample([c for c in poker.DECK if c not in known],52-len(known))
        h=poker.Hand(self.opening,anchor["button"],mode,self.num)
        h.holes=[me,[c or deck.pop() for c in other]]
        run=[]
        for street in (board[:3],board[3:4],board[4:5]):
            if street:
                run.extend([deck.pop(),*street])  # burn before each street
        h.deck=deck+run[::-1]
        # Rebuild only what was public *before* the branch. Starting from
        # prior hands alone would make the river adviser forget the flop.
        h.practice_prefix=[]
        for i,move in self.actions.items():
            if i>index:
                break
            h.practice_prefix.append((h.public_turn(),*move,i))
            h.act(*move)
        if h.board!=board or h.stack!=anchor["stacks"] or h.turn!=0:
            raise ValueError("这一处没能还原。")
        return h


class Book:
    def __init__(self):
        self.tapes=deque(maxlen=31)

    def start(self,h,prior=(),agreement=None):
        self.tapes.append(Tape(h,prior,agreement))

    def settled(self):
        # Reserve slot 31 only for a live hand.
        if len(self.tapes)>30:
            self.tapes.popleft()

    def review(self,num):
        tape=self.get(num)
        # Expired references must not fetch a different table or lead to a dead link.
        available={t.num for t in self.tapes if t.num<tape.num and t.frames[-1]["result"]}
        echoes={}
        for index,echo in tape.echoes.items():
            links=[dict(hand=n,step=i) for n,i in echo["links"] if n in available]
            if links:
                echoes[index]=dict(label=echo["label"],links=links)
        return dict(num=tape.num,frames=tape.frames[:],echoes=echoes)

    def get(self,num,finished=True):
        for tape in reversed(self.tapes):
            if tape.num==num and (not finished or tape.frames[-1]["result"]):
                return tape
        raise ValueError("只能回看这一桌已经结束的牌。")

    def words(self,num,*args):
        for tape in reversed(self.tapes):
            if tape.num==num:
                tape.words(*args)
                break


class Practice:
    """Ephemeral offline branch. No dealer lock while the simulated opponent plays."""
    def __init__(self):
        self.lock=Lock()
        self.version=0
        self.hand=None

    def step(self,body,start=None,prior=(),agreement=None):
        with self.lock:
            if start is not None:
                self.hand=start
                self.agreement=dict(agreement or {})
                self.feel=tablefeel.TableFeel(prior)
                self.feel.start(start.num,start.mode)
                for move in getattr(start,"practice_prefix",()):
                    self.feel.played(*move)
                self.from_stack=start.stack[0]
                events=[]
            else:
                h=self.hand
                if not h or body.get("version")!=self.version or h.turn!=0:
                    raise ValueError("这次试打已经结束，请回到原手重新选。")
                n=len(h.history)
                self.play(h,body["action"],body.get("total",0))
                while h.turn==1:
                    view=h.view(1)
                    view["company"]=self.agreement.copy()
                    view.update(self.feel.read(h.public_turn(),self.agreement))
                    choice=poker.bot(view)
                    self.play(h,*choice,intent=getattr(choice,"intent",""))
                    if "left" in self.agreement:
                        self.agreement["left"]-=1
                        if not self.agreement["left"]:
                            self.agreement={}
                events=h.history[n:]
            h=self.hand
            self.version+=1
            return dict(frame(h),version=self.version,legal=h.legal(),events=events,
                        change=h.stack[0]-self.from_stack,mode=poker.MODES[h.mode])

    def play(self,h,action,total,intent=""):
        public=h.public_turn()
        h.act(action,total)
        self.feel.played(public,action,total,intent=intent)
