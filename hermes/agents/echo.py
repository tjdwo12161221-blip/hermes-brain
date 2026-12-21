"""시험용 AI: 받은 말을 그대로 돌려줌. 구독을 쓰지 않음. 설정 agents.echo.on 일 때만 기기에 보임."""
from pathlib import Path

from .base import Agent
from .runner import Cancelled, Runner


class EchoAgent(Agent):
    key = "echo"
    label = "따라 말하기"
    caps = {"ask": False, "photo": True}

    def __init__(self, store, delay=0.0):
        self.delay = delay
        self.runner = Runner(self.key, store, self._run)

    def _run(self, sid, native, text, files, cancel):
        if self.delay and cancel.wait(self.delay):
            raise Cancelled()
        extra = "".join("\n[첨부] %s" % Path(f).name for f in files)
        return "따라 말하기: " + text + extra, native or sid, None

    def sessions(self):
        return self.runner.rows()

    def detail(self, sid, n=1):
        return self.runner.detail(sid, n)

    def tell(self, sid, text, files=(), mid=None):
        return self.runner.tell(sid, text, files, mid)

    def stop(self, sid):
        return self.runner.stop(sid)

    def status(self):
        return "ready", ""

    def hello(self):
        return True, "따라 말하기: 안녕"
