"""AI 어댑터 계약. AI 하나 = 파일 하나. 뇌 (sessions.py) 는 아래 5 가지만 부릅니다.

세션 id = 어댑터 안 id (앞붙임 없음). 뇌가 "key:" 를 붙여 기기에 보냅니다.
id 글자 = 영문 · 숫자 · _ - . 만, 80 자 이하 (기기 문 검사 · 기기 한도 96 바이트).

세션 줄 (sessions() 가 돌려주는 dict 하나):
  id     어댑터 안 id
  title  세션 이름 (40 자쯤)
  state  "question" | "working" | "stalled" | "done"
  note   한 줄 (70 자쯤)
  text   마지막 답 (1600 자까지)
  ask    마지막 지시 (400 자까지)
  age    마지막 움직임 뒤 초
  since  일하는 중이면 차례 시작 뒤 초, 아니면 None
  req    (선택) 열린 물음 — 2 차 허락 문에서 씀

세션 화면 (detail() 이 돌려주는 dict):
  {"id", "feed": [{"me", "me_imgs", "items": [{"t", "final"}]}], "more"}   최근 차례가 맨 앞
"""

STATES = ("question", "working", "stalled", "done")
STATUS = ("ready", "missing", "logged_out", "limit", "off")   # off = 사용자가 아직 안 켬 (제미나이 동의 전)


class Agent:
    key = ""
    label = ""
    caps = {"ask": False, "photo": False}   # 할 수 있는 것 → 기기는 되는 단추만 보여 줌

    def sessions(self) -> list:
        """1 세션 목록."""
        return []

    def detail(self, sid: str, n: int = 1):
        """2 세션 화면, 없으면 None. n = 최근 차례 몇 개."""
        return None

    def tell(self, sid, text: str, files=()):
        """3 말 넣기 (사진은 files 경로). sid=None 이면 새 세션. 바로 돌아옴 (일은 뒤에서). → (sid, err)"""
        return None, "이 AI 는 말을 못 받아요"

    def stop(self, sid: str):
        """4 지금 차례 멈추기 → err (None = 됨)."""
        return "이 AI 는 멈추기를 못 해요"

    # (선택, 1.5.0) tell(..., mid=) 를 받으면 뇌가 말마다 mid 를 줌 → on_msg(sid, mid, st, via) 로 알림 (뇌가 꽂음).
    # unqueue(sid, mid) → 대기열에서 뺐나 · cut(sid, text, files, mid) → (sid, err) 끼어들기 · seen(sid, items) → 기록에 보인 mid.
    # 없으면 뇌가 self.runner (runner.Runner) 로 대신함.

    def status(self) -> tuple:
        """5 → (STATUS 중 하나, 고치는 한 줄)."""
        return "missing", "설치 안 됨"

    def hello(self) -> tuple:
        """(선택) hermes doctor --hello 전용: 「안녕」 한 번 → (됐나, 한 줄). 세션을 남기지 않는 쪽이 좋음."""
        return False, "시험 없음"
