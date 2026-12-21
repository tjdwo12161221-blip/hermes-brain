import json
import types

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

from hermes import webpush as wp

# RFC 8291 5 · 부록 A 의 예시값 그대로
AS_PRIV = "yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"
UA_PUB = "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
SALT = "DGv6ra1nlYgDCS1FRnbzlw"
AUTH = "BTBZMqHH6r4Tts7J_aSIgg"
BODY = ("DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27ml"
        "mlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPT"
        "pK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN")
APPLE = "https://web.push.apple.com/QAbc-def_123"


def test_encrypt_matches_rfc8291():
    key = ec.derive_private_key(int.from_bytes(wp.unb64u(AS_PRIV), "big"), ec.SECP256R1())
    out = wp.encrypt(b"When I grow up, I want to be a watermelon", wp.unb64u(UA_PUB), wp.unb64u(AUTH),
                     as_key=key, salt=wp.unb64u(SALT))
    assert wp.b64u(out) == BODY


def test_vapid_signs_for_endpoint_origin():
    key = ec.generate_private_key(ec.SECP256R1())
    h = wp.vapid(APPLE, key, 1000)
    t, k = h[len("vapid t="):].split(", k=")
    head, claims, sig = t.split(".")
    c = json.loads(wp.unb64u(claims))
    assert c == {"aud": "https://web.push.apple.com", "exp": 1000 + 12 * 3600, "sub": wp.SUBJECT}
    raw = wp.unb64u(sig)
    der = encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big"))
    pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), wp.unb64u(k))
    pub.verify(der, (head + "." + claims).encode(), ec.ECDSA(hashes.SHA256()))


def _sub(end=APPLE):
    ua = ec.generate_private_key(ec.SECP256R1())
    return {"endpoint": end, "keys": {"p256dh": wp.b64u(wp._raw(ua.public_key())), "auth": wp.b64u(b"x" * 16)}}


def test_only_known_push_servers():
    assert wp.clean_sub(_sub())
    assert wp.clean_sub(_sub("https://fcm.googleapis.com/fcm/send/abc"))
    for bad in ("http://web.push.apple.com/x", "https://evil.example/x", "https://127.0.0.1/x",
                "https://u@web.push.apple.com/x", "https://web.push.apple.com.evil.example/x"):
        assert wp.clean_sub(_sub(bad)) is None, bad
    s = _sub()
    s["keys"]["auth"] = wp.b64u(b"x" * 15)
    assert wp.clean_sub(s) is None


class FakeBrain:
    def __init__(self):
        self.rows, self.set, self.full = [], {}, {}

    def state(self):
        return {"sessions": self.rows}

    def settings(self):
        return self.set


def _push(tmp_path, codes=None):
    sent = []
    t = types.SimpleNamespace(now=1000.0)

    def post(url, body, headers):
        sent.append((url, headers))
        return (codes or {}).get(url, 201)
    p = wp.Push(FakeBrain(), tmp_path, clock=lambda: t.now, post=post)
    return p, sent, t


def test_sends_on_change_not_on_first_look(tmp_path):
    p, sent, t = _push(tmp_path)
    b = p.brain
    b.rows = [{"id": "claude:a", "title": "주문", "state": "working", "note": ""}]
    assert p.tick() == 0                                 # 구독 없음 = 아무것도 안 봄
    assert p.add(_sub()) is None
    assert p.tick() == 0 and not sent                     # 처음 한 번은 보기만
    b.rows = [{"id": "claude:a", "title": "주문", "state": "done", "note": "▸ 요약: 표 고침 · 남은 것 없음"}]
    assert p.tick() == 1
    url, h = sent[-1]
    assert url == APPLE and h["Content-Encoding"] == "aes128gcm" and h["Authorization"].startswith("vapid t=")
    assert p.line(b.rows[0])["b"] == "끝 · 표 고침 · 남은 것 없음"
    assert p.tick() == 0                                 # 그대로면 안 보냄
    b.rows = [{"id": "claude:a", "title": "주문", "state": "question",
               "req": {"id": "claude:a:q-1", "kind": "ask", "questions": [{"q": "어느 쪽으로 할까요?"}]}}]
    assert p.tick() == 1 and p.line(b.rows[0])["b"] == "질문 · 어느 쪽으로 할까요?"


def test_follows_alert_setting(tmp_path):
    p, sent, t = _push(tmp_path)
    b = p.brain
    p.add(_sub())
    b.rows = [{"id": "claude:a", "state": "working"}]
    p.tick()
    b.set = {"alerts": "important"}
    b.rows = [{"id": "claude:a", "state": "done", "note": "됨"}]
    assert p.tick() == 0
    b.set = {"alerts": "off"}
    b.rows = [{"id": "claude:a", "state": "stalled", "note": "한도"}]
    assert p.tick() == 0 and not sent


def test_gone_subscription_dropped(tmp_path):
    p, sent, t = _push(tmp_path, codes={APPLE: 410})
    p.add(_sub())
    assert p.test() == [{"host": "web.push.apple.com", "code": 410}]
    assert p.subs() == []


def test_key_kept(tmp_path):
    p, _, _ = _push(tmp_path)
    k = p.public()
    assert len(wp.unb64u(k)) == 65 and wp.Push(FakeBrain(), tmp_path).public() == k


def test_only_question_and_done_with_clean_text(tmp_path):
    # 1.4.15: 질문 · 끝만 (멈춤은 안 보냄) · 끝 본문 = 요약 줄, 없으면 「▸ 다음」 · 마크다운 뺀 답 앞부분 · 허락 · 여러 질문 표시
    p, sent, t = _push(tmp_path)
    b = p.brain
    p.add(_sub())
    b.rows = [{"id": "claude:a", "state": "working"}]
    p.tick()
    b.rows = [{"id": "claude:a", "state": "stalled", "note": "한도"}]
    assert p.tick() == 0 and not sent                                  # 멈춤 = 안 보냄
    row = {"id": "claude:a", "title": "주문", "state": "done", "note": "짧게 잘린 …",
           "text": "**알겠어요.** 확인해 보니\n- 커밋 안 된 변경은 없어요\n\n▸ 다음: 남은 일 보기 | 멈추기"}
    assert p.line(row)["b"] == "끝 · 알겠어요. 확인해 보니 커밋 안 된 변경은 없어요"
    row["text"] = "▸ 요약: 표 고침 · 올림 · 남은 것 없음\n\n본문 …\n▸ 다음: 끝"
    assert p.line(row)["b"] == "끝 · 표 고침 · 올림 · 남은 것 없음"
    assert p.line(dict(row, text="▸ 다음: a | b"))["b"] == "끝 · 다 됐어요"
    q = {"id": "claude:a", "state": "question", "req": {"kind": "ask", "questions": [{"q": "종류는?"}, {"q": "문구는?"}]}}
    assert p.line(q)["b"] == "질문 · 종류는? (질문 2 개)"
    perm = {"id": "claude:a", "state": "question", "req": {"kind": "perm", "tool": "Bash", "desc": "git push"}}
    assert p.line(perm)["b"] == "질문 · 허락 요청: git push"


def test_open_question_rings_once_more_after_10_min(tmp_path):
    # 1.5.0: 질문 · 허락이 10 분 넘게 열려 있으면 물음마다 한 번 더 (그 뒤론 안 보냄, 새 물음은 다시 셈)
    p, sent, t = _push(tmp_path)
    b = p.brain
    p.add(_sub())
    b.rows = [{"id": "claude:a", "title": "주문", "state": "working"}]
    p.tick()
    q = {"id": "claude:a", "title": "주문", "state": "question",
         "req": {"id": "claude:a:x-1", "kind": "perm", "tool": "Bash", "desc": "git push"}}
    b.rows = [q]
    assert p.tick() == 1
    t.now += 599
    assert p.tick() == 0
    t.now += 2
    assert p.tick() == 1
    assert p.events(b.rows) == [] and p.line(dict(q, _again=True))["b"] == "다시 · 질문 · 허락 요청: git push"
    t.now += 3600
    assert p.tick() == 0                                 # 물음 하나에 한 번만
    b.rows = [dict(q, req=dict(q["req"], id="claude:a:x-2"))]
    assert p.tick() == 1                                 # 새 물음 = 처음 알림
    t.now += 601
    assert p.tick() == 1                                 # 그 물음도 10 분 뒤 한 번 더
    b.set = {"alerts": "off"}
    b.rows = [dict(q, req=dict(q["req"], id="claude:a:x-3"))]
    p.tick()
    t.now += 601
    assert p.tick() == 0                                 # 알림 끔이면 다시 알림도 없음
