import json
import types

import pytest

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
    b.rows = [{"id": "claude:a", "title": "주문", "state": "stalled", "note": "한도를 다 썼어요"}]
    assert p.tick() == 1
    url, h = sent[-1]
    assert url == APPLE and h["Content-Encoding"] == "aes128gcm" and h["Authorization"].startswith("vapid t=")
    assert p.line(b.rows[0]) == {"t": "주문", "b": "멈춤 · 한도를 다 썼어요", "sid": "claude:a"}
    assert p.tick() == 0                                 # 그대로면 안 보냄


@pytest.mark.parametrize("row", [
    {"state": "question", "req": {"id": "claude:a:q-1", "kind": "ask", "questions": [{"q": "어느 쪽으로 할까요?"}]}},
    {"state": "question", "req": {"id": "claude:a:x-1", "kind": "perm", "tool": "Bash", "desc": "git push"}},
    {"state": "done", "note": "▸ 요약: 표 고침"}])
def test_question_and_done_stay_on_the_device(tmp_path, row):
    # 01/02: 질문 · 허락 · 끝 = 기기가 울림. 폰은 조용 (10 분 넘게 열려 있어도), 웹 푸시 · 폰 앱 둘 다
    p, sent, t = _push(tmp_path)
    p.add(_sub())
    p.notes()
    p.brain.rows = [{"id": "claude:a", "title": "주문", "state": "working"}]
    p.tick()
    p.brain.rows = [dict(row, id="claude:a", title="주문")]
    for dt in (5, 601, 3600):
        t.now += dt
        assert p.tick() == 0
    assert not sent and p.notes(p.run, 0)["items"] == []


def test_bell_does_not_ring_the_phone():
    import inspect
    from hermes import cli
    assert "on_ring" not in inspect.getsource(cli.start)


def test_follows_alert_setting(tmp_path):
    p, sent, t = _push(tmp_path)
    b = p.brain
    p.add(_sub())
    b.rows = [{"id": "claude:a", "state": "working"}]
    p.tick()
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


def _stalled(**kw):
    return dict({"id": "claude:b", "title": "새 일", "state": "stalled", "note": "한도를 다 썼어요", "age": 3}, **kw)


def _second_look(tmp_path, rows):
    p, sent, t = _push(tmp_path)
    p.add(_sub())
    p.brain.rows = rows
    assert p.tick() == 0
    return p, sent, t


def test_new_session_that_stalls_before_first_seen(tmp_path):
    # 만들자마자 한도로 멈춘 세션 = 「일하는 중」 을 한 번도 못 봄 → 그래도 알림. 오래전에 멈춘 것이 목록에 새로 들어온 것은 안 보냄
    a = {"id": "claude:a", "state": "working", "age": 1}
    p, sent, t = _second_look(tmp_path, [a])
    p.brain.rows = [_stalled(), a]
    assert p.tick() == 1 and len(sent) == 1
    assert p.tick() == 0
    p.brain.rows = [_stalled(id="claude:old", age=7200), _stalled(id="claude:noage", age=None), _stalled(id="claude:me", note="멈춤"), _stalled(), a]
    assert p.tick() == 0 and len(sent) == 1


def test_error_after_my_stop(tmp_path):
    # 내가 멈춘 세션에 다시 시켰는데 바로 오류 (사이의 「일하는 중」 을 못 봄) = 알림
    p, sent, t = _second_look(tmp_path, [_stalled(note="멈춤")])
    assert p.tick() == 0
    p.brain.rows = [_stalled()]
    assert p.tick() == 1 and len(sent) == 1
    p.brain.rows = [_stalled(note="멈춤")]
    assert p.tick() == 0 and len(sent) == 1
