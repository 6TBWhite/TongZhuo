"""Run from the project directory: python -B -m unittest discover -s tests."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread, Event
import json
import secrets
import time
import unittest

import lesson
import model_api
import room


class MockAPI(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self,*args):
        pass

    def do_POST(self):
        body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        packet=json.loads(body["messages"][1]["content"])
        server=self.server
        server.calls.append((self.client_address[1],packet))
        if server.pause:
            server.pause=False
            server.release.wait(6)
        if server.fail:
            self.send_error(429)
            return
        say="收到。"
        if packet.get("replyTo",{}).get("shown"):
            say="我也亮一张。"
        action="talk"
        if packet["task"]=="出牌":
            action="fold" if "fold" in packet["legal"] else "check"
        reply=dict(action=action,total=0,say=say,lean="even",topic="pin",reveal="second")
        reply.update(getattr(server,"extra",{}))
        raw=json.dumps({"choices":[{"message":{"content":json.dumps(reply)}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def mock_api():
    api=ThreadingHTTPServer(("127.0.0.1",0),MockAPI)
    api.calls=[]
    api.fail=api.pause=False
    api.release=Event()
    api.url=f"http://127.0.0.1:{api.server_port}/v1"
    Thread(target=api.serve_forever,args=(.04,),daemon=True).start()
    return api


def wait_for(ok,limit=5):
    start=time.monotonic()
    while not ok():
        if time.monotonic()-start>limit:
            raise AssertionError("Timed out waiting for local dealer")
        time.sleep(.01)


class Dialogue(unittest.TestCase):
    def setUp(self):
        self.api=mock_api()
        self.folder=TemporaryDirectory()
        self.r=room.Room(Path(self.folder.name))
        self.key=secrets.token_hex()
        self.configure()
        self.send("new",mode="easy",online=True)

    def tearDown(self):
        self.api.release.set()
        with self.r.lock:
            self.r.connect(None)
        self.api.shutdown()
        self.api.server_close()
        self.folder.cleanup()

    def configure(self):
        self.send("configure",url=self.api.url,model="mock",apiKey=self.key)

    def send(self,cmd,**kw):
        return self.r.command(dict(cmd=cmd,seq=self.r.seq,**kw))

    def done(self):
        wait_for(lambda:not self.r.running)
        self.assertFalse(self.r.failure,self.r.failure)
        return self.r.state()

    def test_reuse_per_lane_and_no_replay(self):
        data=self.r.payload("聊天")
        for side in (False,True,False,True):
            self.r.client.decide(dict(data,spontaneous=side))
        a,b,c,d=[port for port,_ in self.api.calls]
        self.assertEqual((a,b),(c,d))
        self.assertNotEqual(a,b)
        self.api.fail=True
        with self.assertRaises(model_api.ModelError):
            self.r.client.decide(data)
        self.assertEqual(len(self.api.calls),5)
        self.assertNotIn(self.key,repr(self.r.client))
        self.assertNotIn(self.key,str(self.api.calls))

    def test_wait_and_sizing(self):
        start=time.monotonic()
        self.assertEqual(self.send("reply",line="稍等一下")["beat"],"heard")
        time.sleep(1.35)
        self.assertEqual(self.api.calls,[])
        seq=self.r.seq
        self.send("sizing",hand=1)
        self.assertEqual(self.r.seq,seq)
        time.sleep(.8)
        self.assertEqual(self.api.calls,[])
        self.done()
        self.assertGreater(time.monotonic()-start,2.5)
        self.assertEqual(len(self.api.calls),1)
        self.assertNotIn("holes",self.api.calls[0][1])

    def test_join_and_anchor(self):
        self.send("reply",line="这手")
        self.send("reply",line="我先来")
        self.send("act",action="raise",total=30)
        wait_for(lambda:len(self.api.calls)==1,1.5)
        packet=self.api.calls[0][1]
        self.assertEqual(packet["leadIn"][0]["text"],"这手")
        self.assertEqual(packet["replyTo"]["text"],"我先来")
        self.assertEqual(packet["replyTo"]["bets"],[5,10])
        self.assertIn("30",packet["afterWords"][0])
        self.assertEqual(packet["holes"],[[],self.r.hand.holes[1]])
        self.assertIn("basis",packet["suggestion"])
        wait_for(lambda:len(self.r.chat)==3)
        self.assertFalse(self.r.hand.result)
        settled=self.done()
        self.assertEqual(len(self.api.calls),1)
        self.assertEqual(settled["game"]["net"],10)
        self.assertEqual(settled["game"]["holes"][1],[])
        self.assertNotIn("basis",str(settled))

    def test_show_from_both_sides(self):
        with self.assertRaises(ValueError):
            self.send("show",hand=1,cards="both")
        self.send("act",action="fold")
        h=self.r.hand
        before=h.stack[:],h.pot,h.history[:]
        with self.assertRaises(ValueError):
            self.send("show",hand=1,cards="first",react=True)
        self.send("show",hand=1,cards="first")
        self.assertEqual(self.api.calls,[])
        with self.assertRaises(ValueError):
            self.send("show",hand=1,cards="first")
        self.send("react",on=True)
        self.assertTrue(room.Room(Path(self.folder.name)).react)
        self.send("show",hand=1,cards="both",react=True)
        state=self.done()
        self.assertEqual(len(self.api.calls),1)
        packet=self.api.calls[0][1]
        self.assertNotIn("holes",packet)
        self.assertEqual(packet["replyTo"]["shown"],[h.holes[0][1]])
        self.assertEqual(packet["settlement"]["playerUp"],h.holes[0])
        self.assertEqual(state["game"]["holes"][1],[None,h.holes[1][1]])
        self.assertEqual(state["shown"],h.holes[0])
        self.assertEqual(before,(h.stack,h.pot,h.history))
        self.assertEqual(len(state["showLog"][1]),3)
        self.assertNotIn(self.key,self.r.path.read_text("utf8")+str(state))
        self.send("next")
        with self.assertRaises(ValueError):
            self.send("show",hand=1,cards="first")

    def test_late_reply_and_bookmark(self):
        self.send("act",action="fold")
        self.api.pause=True
        self.send("reply",line="下次聊音乐吧")
        wait_for(lambda:len(self.api.calls)==1)
        self.send("next")
        self.api.release.set()
        state=self.done()
        self.assertEqual(state["chat"][-1][0],1)
        self.assertTrue(state["refs"][1]["late"])
        self.assertFalse(state["game"]["holes"][1])
        self.assertIn(1,state["showLog"])
        self.send("reply",line="接着说")
        self.done()
        packet=self.api.calls[-1][1]
        self.assertEqual(packet["sideTalk"][0][2],"下次聊音乐吧")
        self.assertEqual(packet["replyTo"]["justBefore"]["hand"],1)
        self.assertEqual(packet["replyTo"]["hand"],2)
        self.assertEqual(packet["session"]["对手赢"],1)
        self.assertFalse(self.r.state()["game"]["holes"][1])

    def test_reconfigure_retires_old_context_and_inflight(self):
        self.send("act",action="fold")
        self.send("reply",line="旧话题")
        self.done()
        old=self.r.client
        self.api.pause=True
        self.send("reply",line="旧消息")
        wait_for(lambda:len(self.api.calls)==2)
        self.configure()
        self.send("reply",line="新消息")
        self.done()
        self.api.release.set()
        packet=self.api.calls[-1][1]
        self.assertNotIn("旧",str(packet))
        self.assertNotIn("sideTalk",packet)
        self.assertNotEqual(self.api.calls[1][0],self.api.calls[2][0])
        with self.assertRaises(model_api.ModelError):
            old.decide(self.r.payload("聊天"))
        self.send("disconnect")
        time.sleep(.08)
        self.assertEqual(len(self.r.chat),5)
        self.assertFalse(self.r.online)

    def test_draft_holds_then_reconsiders(self):
        self.send("personal",on=True)
        self.send("act",action="raise",total=40)
        self.api.pause=True
        self.send("personal_move")
        self.send("draft",stamp=1,hand=1,writing=True)
        self.api.release.set()
        wait_for(lambda:self.r.decision.choice is not None)
        self.assertFalse(self.r.hand.result)
        self.send("reply",line="等等")
        self.done()
        self.assertEqual(len(self.api.calls),2)
        self.assertFalse(self.api.calls[-1][1]["beforeMessage"]["executed"])
        self.assertTrue(self.r.hand.result)
        self.assertEqual(self.send("personal",on=False)["game"]["mode"],"easy")

    def test_offline_switch_retires_pending_chat(self):
        self.send("online",on=False)
        self.send("personal",on=True)
        self.send("reply",line="稍后")
        state=self.send("personal",on=False)
        self.assertFalse(state["online"])
        self.assertFalse(state["jobs"])
        self.assertEqual(len(self.api.calls),0)

    def test_failed_decision_uses_only_its_own_fallback(self):
        self.api.fail=True
        self.send("initiative",on=True)
        self.send("act",action="raise",total=100)
        self.send("bot")
        wait_for(lambda:not self.r.running)
        self.assertEqual(len(self.api.calls),1)
        self.assertFalse(self.r.initiative)
        self.assertFalse(self.r.retry)
        self.assertIn("本地建议",self.r.failure)
        self.send("new",mode="mid",personal=True,online=True)
        self.send("act",action="call")
        self.send("personal_move")
        wait_for(lambda:not self.r.running)
        self.assertTrue(self.r.retry)
        self.assertEqual(len(self.api.calls),2)
        self.assertEqual(self.r.hand.turn,1)
        self.send("personal",on=False)
        self.assertFalse(self.r.retry)

    def test_unfinished_postgame_reply_can_be_replaced(self):
        self.send("act",action="fold")
        self.api.pause=True
        self.send("reply",line="我想问")
        wait_for(lambda:len(self.api.calls)==1)
        self.send("reply",line="刚才那手")
        self.api.release.set()
        state=self.done()
        self.assertEqual(len(state["chat"]),3)
        self.assertEqual(len(self.api.calls),2)
        packet=self.api.calls[-1][1]
        self.assertEqual(packet["leadIn"][0]["text"],"我想问")
        self.assertEqual(packet["replyTo"]["text"],"刚才那手")
        self.assertEqual(state["game"]["holes"][1],[None,self.r.hand.holes[1][1]])

    def test_queued_group_retires_on_switch(self):
        self.send("reply",line="不要发送")
        self.send("disconnect")
        self.assertFalse(self.r.jobs)
        self.assertFalse(self.api.calls)
        self.assertEqual(self.r.hand.stack,[995,990])


class Practice(unittest.TestCase):
    def test_both_lessons_and_offline(self):
        for free in (False,True):
            game=lesson.Lesson()
            h=game.command(dict(op="free" if free else "guided"))
            if not free:
                h=game.command(dict(op="act",action="fold",version=h["version"]))
                h=game.command(dict(op="undo",version=h["version"]))
            while not h["result"]:
                action="call" if "call" in h["legal"] else "check"
                h=game.command(dict(op="act",action=action,version=h["version"]))
            self.assertEqual(sum(h["stacks"]),2000)
            self.assertTrue(h["show"])
            self.assertEqual(len(h["best"][0]),5)
        with TemporaryDirectory() as folder:
            for mode in ("easy","mid","hard"):
                r=room.Room(Path(folder))
                r.command(dict(cmd="new",seq=0,mode=mode,online=False))
                while not r.hand.result:
                    legal=r.hand.legal()
                    action="call" if "call" in legal else "check"
                    r.command(dict(cmd="bot" if r.hand.turn else "act",seq=r.seq,action=action))
                self.assertEqual(sum(r.hand.stack),2000)
                self.assertEqual(sum(r.hand.invested),r.hand.pot)
                self.assertTrue(r.hand.show)
                self.assertFalse(r.jobs)
                with self.assertRaises(ValueError):
                    r.command(dict(cmd="show",hand=1,seq=r.seq,cards="both"))
