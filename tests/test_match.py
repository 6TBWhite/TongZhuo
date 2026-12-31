"""Offline rules and privacy regressions. All traffic terminates at a loopback fixture."""
import random
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import poker
import room
from test_table import mock_api, wait_for


class Matches(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.r=room.Room(self.folder)

    def send(self,cmd,**kw):
        return self.r.command(dict(cmd=cmd,seq=self.r.seq,**kw))

    def test_limits_rematch_and_preferences(self):
        for chips in (200,500,1000,2000):
            for limit in (0,10,20,50):
                s=self.send("new",mode="mid",online=False,chips=chips,limit=limit)
                self.assertEqual(s["game"]["stacks"],[chips-5,chips-10])
                self.assertEqual(room.Room(self.folder).rules,(chips,limit))
        for chips,limit in [(100,10),(500,True),(500,11),("500",10)]:
            with self.assertRaises(ValueError):
                self.send("new",mode="hard",online=False,chips=chips,limit=limit)
        self.assertEqual(room.Room(self.folder).rules,(2000,50))
        s=self.send("new",mode="easy",online=False,chips=200,limit=10)
        first=s["game"]["num"]
        for n in range(10):
            self.assertEqual(self.r.match_state()["done"],n)
            with self.assertRaises(ValueError):
                self.send("rematch")
            self.r.play("fold",0)
            if n<9:
                self.send("next")
        m=self.r.match_state()
        self.assertEqual((m["done"],m["net"],m["tally"],m["end"]),(10,0,[5,5,0],"打满手数"))
        with self.assertRaises(ValueError):
            self.send("next")
        s=self.send("rematch")
        self.assertEqual((s["match"]["done"],s["match"]["first"],s["game"]["stacks"]),(0,first+10,[195,190]))
        self.assertEqual(self.send("review",hand=first)["num"],first)
        self.send("new",mode="mid",online=False)
        with self.assertRaises(ValueError):
            self.send("review",hand=first)
        (self.folder/room.MATCH_PREF).write_text("invalid",encoding="utf8")
        self.assertEqual(room.Room(self.folder).rules,(1000,0))

    def test_early_end_and_blind_settlement(self):
        self.send("new",mode="mid",online=False,chips=200,limit=50)
        r=self.r
        r.hand.holes=[["Ah","As"],["Kc","Qh"]]
        r.hand.deck="2h 4h 6c 7c 5s 3d Ts Jd".split()[::-1]
        self.send("act",action="raise",total=200)
        self.assertFalse(r.match_state()["end"])
        self.assertEqual(r.match_state()["net"],0)
        r.play("call",0)
        self.assertEqual(r.match_state()["end"],"筹码用尽")
        self.assertEqual(sum(r.hand.stack),400)
        self.send("rematch")
        r.play("raise",199)
        r.play("fold",0)
        # A short remaining stack can settle a hand without a single click.
        r.hand.stack=[397,3]
        s=self.send("next")
        self.assertTrue(s["game"]["result"])
        self.assertEqual(s["match"]["done"],2)
        self.assertEqual(sum(s["game"]["stacks"]),400)

    def test_replay_visibility_branch_prefix_and_window(self):
        r=self.r
        self.send("new",mode="hard",online=False)
        r.play("call",0)
        with self.assertRaises(ValueError):
            self.send("review",hand=1)
        for action,amount in [("check",0),("check",0),("raise",30),("call",0),("check",0),
                              ("raise",100),("fold",0)]:
            r.play(action,amount)
        tape=r.book.get(1)
        end=self.send("review",hand=1)
        self.assertTrue(all(not frame["holes"][1] for frame in end["frames"]))
        self.assertNotIn("basis",str(end))
        before=r.state(),r.path.read_bytes()
        trial=r.practice.step({},tape.branch(6,"hard"),tape.prior,tape.agreed_at(6))
        self.assertEqual(trial["board"],r.hand.board)
        self.assertEqual(len(r.practice.feel.live.line),1)
        self.assertEqual(len(r.feel.live.line),2)
        self.assertFalse(trial["holes"][1])
        self.assertEqual(trial["holes"][0],r.hand.holes[0])
        self.assertEqual((r.state(),r.path.read_bytes()),before)
        for _ in range(30):
            self.send("next")
            r.play("fold",0)
        with self.assertRaises(ValueError):
            self.send("review",hand=1)
        self.assertEqual(self.send("review",hand=2)["num"],2)

    def test_same_price_different_reads(self):
        calls=[]
        for mode in ("easy","mid","hard"):
            with patch.object(poker,"rng",random.Random(117)):
                h=poker.Hand([500,500],0,mode,1)
                h.act("raise",50)
                view=h.view(1)
                calls.append(sum(poker._choose(view,.3,.35)[0]=="call" for _ in range(900)))
            view.update(suggestion={"action":"call","total":0},spot="test")
            actual=poker.repertoire(view)
            if mode=="easy":
                self.assertNotIn("raise",actual)
            else:
                self.assertEqual(actual["raise"][1],150 if mode=="mid" else 500)
            self.assertEqual(h.legal()["raise"][1],500)
        self.assertGreater(calls[0],calls[1])
        self.assertGreater(calls[1],calls[2])

    def test_check_raise_and_counterplay(self):
        for mode in ("easy","mid","hard"):
            t=self.r
            self.send("new",mode=mode,online=False,chips=500,limit=20)
            def flop():
                t.play("call",0)
                t.play("check",0)
            def advance():
                self.send("next")
                t.play("fold",0)
                self.send("next")
            for _ in range(2):
                flop()
                t.play("check",0)
                t.play("raise",30)
                t.play("fold",0)
                advance()
            flop()
            with patch("poker.equity",return_value=.88),patch.object(poker.rng,"random",return_value=.38):
                pick=t.suggestion()
            if mode=="easy":
                self.assertEqual(pick["action"],"raise")
                continue
            self.assertEqual(pick["intent"],"trap")
            t.fast_play(pick)
            t.play("check",0)
            t.play("raise",10)
            t.play("fold",0)
            advance()
            flop()
            self.assertEqual(bool(t.seat_view()["_style"].get("changed")),mode=="hard")
            self.assertNotIn("_style",str(t.state()))


class TableTalk(TestCase):
    def setUp(self):
        self.api=mock_api()
        self.folder=TemporaryDirectory()
        self.r=room.Room(Path(self.folder.name))
        self.configure()
        self.send("new",mode="mid",online=True,banter=True)

    def configure(self):
        self.key=secrets.token_hex(16)
        self.send("configure",url=self.api.url,model="local-test",apiKey=self.key)

    def tearDown(self):
        self.api.release.set()
        with self.r.lock:
            self.r.connect(None)
        self.api.shutdown()
        self.api.server_close()
        self.folder.cleanup()

    def send(self,cmd,**kw):
        return self.r.command(dict(cmd=cmd,seq=self.r.seq,**kw))

    def settle(self):
        def after(*_):
            self.r.mood.until=float("inf")
            return True
        with patch.object(self.r.mood,"after",after):
            self.send("act",action="fold")

    def test_combined_reveal_is_atomic_and_once(self):
        self.settle()
        before=self.r.state()
        self.assertFalse(before["react"])
        for invalid in (dict(line=" "),dict(cards="other"),dict(hand=2),dict(review={"hand":1,"step":0})):
            args=dict(hand=1,line="看这张",cards="first")
            args.update(invalid)
            with self.assertRaises(ValueError):
                self.send("reply",**args)
            self.assertEqual(before,self.r.state())
        self.send("reply",line="看这张",cards="first",hand=1)
        wait_for(lambda:not self.r.running)
        self.assertFalse(self.r.failure)
        self.assertEqual(len(self.api.calls),1)
        packet=self.api.calls[0][1]
        mine=self.r.hand.holes[0]
        self.assertEqual(packet["replyTo"]["text"],"看这张")
        self.assertEqual(packet["replyTo"]["shown"],mine[:1])
        self.assertEqual(packet["settlement"]["playerUp"],[mine[0],None])
        self.assertNotIn("holes",packet)
        self.assertNotIn("_style",packet)
        self.assertEqual(len(self.r.chat),2)
        self.assertEqual(self.r.reveals[0],mine[:1])
        self.assertEqual(self.r.match_state(),before["match"])
        self.assertFalse(self.r.can_speak())
        tape=self.send("review",hand=1)["frames"]
        self.assertFalse(tape[-2]["holes"][1])
        self.assertEqual(tape[-1]["holes"][1],[None,self.r.hand.holes[1][1]])
        self.assertIn("看这张 · 亮牌",tape[-2]["line"])
        self.assertNotIn(self.key,str(tape)+self.r.path.read_text("utf8"))

    def test_ask_and_replace_provider(self):
        self.api.extra={"spark":"save","playAlong":{"table":"serious"}}
        self.r.play("raise",30)
        self.r.play("fold",0,local=True,basis="对照依据")
        marker=secrets.token_hex()
        self.send("reply",line=marker)
        wait_for(lambda:not self.r.running)
        self.assertTrue(self.r.mood.spark)
        self.assertEqual(self.r.agreement.table,"serious")
        ref=dict(hand=1,step=2)
        self.send("reply",line="请解释",review=ref)
        wait_for(lambda:not self.r.running)
        self.assertEqual(self.api.calls[-1][1]["replyTo"]["review"]["basis"],"对照依据")
        old=self.r.match_state()
        self.configure()
        self.assertFalse(self.r.mood.spark)
        self.assertEqual(self.r.agreement.table,"normal")
        self.assertEqual(self.r.match_state(),old)
        self.assertIn(marker,str(self.send("review",hand=1)))
        with self.assertRaises(ValueError):
            self.send("reply",line="再问",cards="both",hand=1,review=ref)
        self.assertFalse(self.r.hero_up)
        self.send("reply",line="新接口")
        wait_for(lambda:not self.r.running)
        packet=self.api.calls[-1][1]
        for item in (marker,"对照依据","sideTalk","recentExchange","privateReads"):
            self.assertNotIn(item,str(packet))
        self.assertNotIn("对照依据",self.r.path.read_text("utf8"))

    def test_single_aside_budget_and_no_unasked_flip(self):
        self.settle()
        self.assertTrue(self.r.can_speak())
        self.send("speak")
        wait_for(lambda:self.r.aside is None)
        self.assertTrue(self.r.banter_used)
        self.send("speak")
        self.assertEqual(len(self.api.calls),1)
        packet=self.api.calls[0][1]
        self.assertTrue(packet["spontaneous"])
        self.assertNotIn("holes",packet)
        self.assertNotIn("privateReads",packet)
        self.assertFalse(self.r.face_up)
        self.assertEqual(len(self.r.chat),1)
        self.send("next")
        self.assertFalse(self.r.banter_used)

    def test_aside_cancelled_by_selection_or_draft(self):
        self.api.pause=True
        self.settle()
        self.send("speak")
        wait_for(lambda:self.api.calls)
        self.send("draft",writing=True,stamp=1,hand=1)
        self.send("draft",writing=False,stamp=2,hand=1)
        self.api.release.set()
        wait_for(lambda:self.r.aside is None)
        self.assertEqual(self.r.chat,[])
        self.assertTrue(self.r.banter_used)

    def test_pause_interrupts_inflight_move(self):
        self.api.pause=True
        self.send("personal",on=True)
        self.send("act",action="raise",total=50)
        self.send("personal_move")
        wait_for(lambda:self.api.calls)
        frozen=self.send("pause_table")["game"]
        self.api.release.set()
        wait_for(lambda:not self.r.running)
        self.assertEqual(frozen,self.send("bot")["game"])
        self.assertEqual(frozen,self.send("resume_table")["game"])
        self.assertEqual(len(self.api.calls),1)

    def test_postgame_optional_and_no_second_budget(self):
        for personal,banter in ((True,True),(False,False)):
            self.send("new",mode="mid",personal=personal,online=True,banter=banter)
            self.settle()
            self.assertFalse(self.r.can_speak())
        self.assertFalse(self.api.calls)
