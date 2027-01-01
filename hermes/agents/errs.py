"""AI 도구가 영어로 낸 오류 → 쉬운 한 줄 (1.6.12). 모르는 글은 그대로."""
import re

AGAIN = "잠시 뒤 「이어서 해 줘」 라고 보내 보세요"
RULES = (
    (r"usage limit|hit your limit|limit reached|(5-hour|weekly|session) limit|credit balance", "클로드 사용 한도를 다 썼어요 · 풀리면 「이어서 해 줘」 라고 보내 보세요"),
    (r"/login|invalid api key|oauth token|authentication_error|not logged in|\b401\b", "클로드 로그인이 풀렸어요 · 제어 앱 「AI · 계정」 에서 「로그인」 을 눌러 주세요"),
    (r"prompt is too long|context (window|length)|too many tokens", "대화가 너무 길어 멈췄어요 · 새 세션을 열어 이어 가 주세요"),
    (r"overloaded|api_error|internal server error|rate.?limit|\b(429|5\d\d)\b", "AI 쪽이 바빠 멈췄어요 · " + AGAIN),
    (r"connection|econn|enotfound|etimedout|fetch failed|network|timed? ?out", "인터넷이 끊겨 멈췄어요 · " + AGAIN),
)
JSON = re.compile(r"[\s:·]*\{.*", re.S)


def ko(text):
    """아는 오류 = 「쉬운 말 (원문 앞부분)」, 모르는 것 · 빈 글 = 그대로."""
    s = str(text or "")
    for pat, msg in RULES:
        if re.search(pat, s, re.I):
            raw = " ".join(JSON.sub("", s).split("|")[0].split())[:80]
            return "%s (%s)" % (msg, raw) if raw else msg
    return text
