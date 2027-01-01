"""폰 알림 (1.4.12, 웹 푸시): 홈 화면에 추가한 가상 기기 화면이 「알림 켜기」 를 누르면 구독을 받아 두고,
기기에 보이는 세션이 질문 · 멈춤 · 끝으로 바뀌면 (1.6.15 부터 멈춤도: 한도 · 로그인 풀림 · 오류) 그 구독으로 짧은 글 하나를 보냄. 알림 소리 · 진동은 폰이 냄.

구독 = 브라우저가 준 {endpoint, keys: {p256dh, auth}} (자료 폴더 push_subs.json, SUB_MAX 개까지).
보내는 곳 = 구독 endpoint 뿐이고, 그것도 이름난 푸시 서버 (애플 · 구글 · 모질라 · MS) 만 받음.
글 암호 = RFC 8291 (aes128gcm), 보낸 이 증명 = VAPID (RFC 8292, ES256). 키 = 자료 폴더 push_key.pem (만든 뒤 그대로).
기기 설정 「알림 소리」 를 따름: 끔 = 안 보냄 · 질문 · 멈춤만 = 끝은 안 보냄.
끝 본문 = 답의 「▸ 요약:」 줄, 없으면 「▸ 다음」 줄 · 마크다운 기호를 뺀 답 앞부분.
녹음 멈춤 (1.6.3): 열린 회의 녹음에 소리가 15 초 넘게 안 오면 멈출 때마다 한 번 (알림 설정과 상관없이).
다시 알림 (1.5.0): 질문 · 허락이 10 분 넘게 열려 있으면 그 물음마다 한 번 더 (본문 앞 「다시 · 」).
폰 앱 (1.6.11): 웹 푸시가 없는 앱 화면은 같은 글을 notes() 로 가져가 직접 띄움 (GET /api/web/notes, 메모리에 NOTE_MAX 개).
두 번 울림 막기 (1.6.15): 앱이 붙어 있는 동안 안드로이드 크롬 구독은 쉼. 앱이 LATE_GAP_S 안에 안 가져가면 그때 크롬이 울림.
열쇠를 바꾸면 (1.6.15) 구독 · 밀린 글을 다 버림 (clear) = 잃어버린 폰엔 알림도 로그인 숫자도 안 감.
"""
import base64
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import ssl
import struct
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .agents.runner import one_line
from .config import write_atomic

log = logging.getLogger("hermes.push")
SUB_MAX = 5
END_N = 1024                                            # endpoint 글자 수 상한
HOSTS = ("web.push.apple.com", "fcm.googleapis.com", "updates.push.services.mozilla.com")
HOST_ENDS = (".push.apple.com", ".notify.windows.com")
SUBJECT = "https://github.com/tjdwo12161221-blip/hermes-brain"   # VAPID sub (애플은 https · mailto 만 받음)
TTL = 6 * 3600                                          # 폰이 꺼져 있으면 푸시 서버가 들고 있는 시간
EVERY = 5                                               # 상태 보는 간격 (초)
REPEAT_S = 600                                          # 같은 세션 · 같은 상태는 10 분 안에 다시 안 보냄
AGAIN_S = 600                                           # 질문이 이만큼 열려 있으면 한 번 더
LATE_GAP_S, LATE_S = 30, 3600                           # 못 간 알림 (인터넷 끊김 · 푸시 서버 사정) 다시 보내는 간격 · 이만큼 지나면 그만
TITLE_N, BODY_N = 40, 110
NOTE_MAX = 50                                           # 폰 앱이 가져갈 알림을 들고 있는 수
APP_S = 7 * 86400                                       # 앱이 이만큼 안 오면 듣는 앱이 없는 것으로 봄 (글은 TTL 지난 것을 안 줌)
APP_SAVE_S = 300                                        # 앱이 온 때를 파일에 적는 간격 (뇌를 다시 켜도 앱이 붙기 전 알림을 모으게)
WAITERS = 8                                             # 한꺼번에 기다리는 요청 (넘으면 오래된 것부터 빈 답)
HEAD = {"question": "질문", "stalled": "멈춤", "done": "끝"}   # 이 상태로 바뀌면 알림
APP_LIVE_S = 15                                         # 앱이 이 안에 왔으면 붙어 있는 것으로 봄 (받고 다시 묻는 사이)
CHROME = "fcm.googleapis.com"                           # 안드로이드 · PC 크롬의 푸시 서버
SUM_HEAD = ("▸ 요약:", "▸ 요약 :", "▸ 요약：")
NEXT_HEAD = "▸ 다음"
MD = re.compile(r"\*\*|__|`|^#{1,6}\s+|^\s*(?:[-*•]|\d+\.)\s+|^\s*>\s?", re.M)   # 알림 글에 안 맞는 마크다운 기호
TEST = {"t": "Collo", "b": "시험 알림이에요. 이게 보이면 폰 알림이 됩니다.", "sid": "test"}


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def unb64u(s):
    s = str(s or "").strip()
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _hkdf(salt, ikm, info, n):
    prk = hmac.new(salt, ikm, hashlib.sha256).digest()
    return hmac.new(prk, info + b"\x01", hashlib.sha256).digest()[:n]


def _raw(pub):
    return pub.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def encrypt(data, ua_public, auth, as_key=None, salt=None):
    """RFC 8291 글 하나 (레코드 하나, 크기 4096). ua_public = 65 바이트, auth = 16 바이트."""
    as_key = as_key or ec.generate_private_key(ec.SECP256R1())
    salt = salt or os.urandom(16)
    ua = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_public)
    as_pub = _raw(as_key.public_key())
    shared = as_key.exchange(ec.ECDH(), ua)
    ikm = _hkdf(auth, shared, b"WebPush: info\x00" + ua_public + as_pub, 32)
    cek = _hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12)
    body = AESGCM(cek).encrypt(nonce, data + b"\x02", None)
    return salt + struct.pack(">IB", 4096, len(as_pub)) + as_pub + body


def vapid(endpoint, key, now):
    """Authorization 머리 (VAPID t= · k=)."""
    u = urllib.parse.urlsplit(endpoint)
    head = b64u(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
    claims = b64u(json.dumps({"aud": "%s://%s" % (u.scheme, u.netloc), "exp": int(now) + 12 * 3600, "sub": SUBJECT},
                             separators=(",", ":")).encode())
    r, s = decode_dss_signature(key.sign((head + "." + claims).encode("ascii"), ec.ECDSA(hashes.SHA256())))
    sig = b64u(r.to_bytes(32, "big") + s.to_bytes(32, "big"))
    return "vapid t=%s.%s.%s, k=%s" % (head, claims, sig, b64u(_raw(key.public_key())))


def host_ok(endpoint):
    u = urllib.parse.urlsplit(str(endpoint or ""))
    h = (u.hostname or "").lower()
    return u.scheme == "https" and not u.username and (h in HOSTS or h.endswith(HOST_ENDS))


def clean_sub(d):
    """브라우저 구독 → {endpoint, p256dh, auth} 또는 None (모양 · 곳이 이상함)."""
    if not isinstance(d, dict):
        return None
    end, keys = d.get("endpoint"), d.get("keys")
    if not isinstance(end, str) or not 0 < len(end) <= END_N or not host_ok(end) or not isinstance(keys, dict):
        return None
    try:
        p, a = unb64u(keys.get("p256dh")), unb64u(keys.get("auth"))
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), p)
    except Exception:
        return None
    if len(p) != 65 or len(a) != 16:
        return None
    return {"endpoint": end, "p256dh": b64u(p), "auth": b64u(a)}


_CTX = []


def _ctx():
    """윈도우 자체 인증서 검증 (truststore). 파이썬 기본 검증은 윈도우가 아직 안 받아 둔 뿌리 인증서를 몰라서
    애플 푸시 서버 (COMODO ECC 뿌리) 에 「인증서 확인 실패」 로 못 붙음 (12/19 이 PC 에서 확인)."""
    if not _CTX:
        try:
            import truststore
            _CTX.append(truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT))
        except Exception:
            _CTX.append(ssl.create_default_context())
    return _CTX[0]


def _post(url, body, headers, timeout=15):
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ctx()) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def _summary(text):
    """끝 알림 본문: 답 속 「▸ 요약:」 줄, 없으면 「▸ 다음」 줄 · 마크다운 기호를 뺀 답 앞부분."""
    lines = [x.strip() for x in str(text or "").splitlines()]
    for x in lines:
        for h in SUM_HEAD:
            if x.startswith(h):
                return x[len(h):].strip()
    return " ".join(y for y in (MD.sub("", x).strip() for x in lines if not x.startswith(NEXT_HEAD)) if y)


class Push:
    def __init__(self, brain, data, clock=time.time, post=_post):
        self.brain, self.clock, self.post = brain, clock, post
        self.kp, self.sp = data / "push_key.pem", data / "push_subs.json"
        self._lk = threading.Lock()
        self._key = None
        self._prev = None                               # 세션 id -> (상태, 물음 id), 처음 한 번은 보기만
        self._sent = {}                                 # (id, 상태, 물음 id) -> 보낸 시각
        self._asked = {}                                # (id, 물음 id) -> 처음 본 시각 (다시 알림)
        self._stall = {}                                # 녹음 id -> 알린 멈춤 (마지막 소리 시각)
        self._again = set()                             # 다시 알린 (id, 물음 id)
        self._late = {}                                 # (구독 주소, sid) -> [구독, 글, 상태, 처음, 다음 때] = 못 가서 들고 있는 것
        self.run = secrets.token_hex(4)                 # 뇌를 켤 때마다 바뀜 = 순번이 새로 시작했다는 표시
        self._cv = threading.Condition()
        self._notes, self._n, self._turn, self._waiting = [], 0, 0, 0   # 폰 앱 몫: 글 · 순번 · 기다림 차례 · 지금 기다리는 수
        self.ap = data / "push_app.json"                # 앱이 마지막으로 온 때
        self._app_at = self._app_saved = self._app_read()
        self._got = 0                                   # 앱이 받았다고 한 마지막 순번

    # ---- 키 · 구독 ----
    def key(self):
        with self._lk:
            if self._key is None:
                if self.kp.exists():
                    self._key = serialization.load_pem_private_key(self.kp.read_bytes(), None)
                else:
                    self._key = ec.generate_private_key(ec.SECP256R1())
                    write_atomic(self.kp, self._key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                                  serialization.NoEncryption()).decode("ascii"))
                    log.info("폰 알림 키를 만들었어요")
            return self._key

    def public(self):
        return b64u(_raw(self.key().public_key()))

    def subs(self):
        try:
            d = json.loads(self.sp.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return [s for s in d if clean_sub({"endpoint": s.get("endpoint"), "keys": s})] if isinstance(d, list) else []

    def _save(self, subs):
        write_atomic(self.sp, json.dumps(subs[-SUB_MAX:], ensure_ascii=False, indent=1))

    def add(self, d, phone=None):
        """phone: 폰 브라우저 = 참 · PC = 거짓 · 모름 = None (폰 앱이 받으면 쉬는 것은 PC 가 아닌 크롬만)."""
        s = clean_sub(d)
        if not s:
            return "구독 모양이 이상하거나 모르는 푸시 서버예요"
        with self._lk:
            subs = [x for x in self.subs() if x["endpoint"] != s["endpoint"]] + [dict(s, at=int(self.clock()), **({} if phone is None else {"phone": bool(phone)}))]
            self._save(subs)
        log.info("폰 알림 구독 %s", urllib.parse.urlsplit(s["endpoint"]).hostname)
        return None

    def remove(self, endpoint):
        with self._lk:
            subs = self.subs()
            left = [x for x in subs if x["endpoint"] != endpoint]
            if len(left) != len(subs):
                self._save(left)
            return len(subs) - len(left)

    def clear(self):
        """구독 · 못 간 글 · 앱 몫 글을 다 버림 (열쇠를 새로 만들 때) → 버린 구독 수. 쓰던 폰은 다시 로그인해 열면 또 이어짐."""
        with self._lk:
            n = len(self.subs())
            self._save([])
        self._late.clear()
        with self._cv:
            self._notes = []
        return n

    # ---- 폰 앱 (1.6.11) ----
    def _app_read(self):
        try:
            return float(json.loads(self.ap.read_text(encoding="utf-8"))["at"])
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def _app_seen(self):
        now = self._app_at = self.clock()
        if self._app_saved is None or abs(now - self._app_saved) >= APP_SAVE_S:
            self._app_saved = now
            try:
                write_atomic(self.ap, json.dumps({"at": int(now)}))
            except OSError:
                log.warning("앱이 온 때를 못 적었어요")

    def app_on(self):
        return self._app_at is not None and self.clock() - self._app_at < APP_S

    def app_live(self):
        """앱이 지금 붙어 있나 (기다리는 중이거나 방금 왔음)."""
        return self._waiting > 0 or (self._app_at is not None and self.clock() - self._app_at < APP_LIVE_S)

    def note(self, obj):
        """폰 앱 몫으로 글 하나 (듣는 앱이 없으면 안 모음) → 순번 (안 모았으면 0)."""
        with self._cv:
            if not self.app_on():
                return 0
            self._n += 1
            sid = str(obj.get("sid") or "")             # 세션 알림 (어댑터:id) = 누르면 그 세션으로 (1.6.12). 「어댑터:_」 = 로그인 · 한도 줄
            u = "/device" + ("?sid=" + urllib.parse.quote(sid, safe="") if ":" in sid and not sid.endswith(":_") else "")
            self._notes = (self._notes + [dict(obj, n=self._n, at=int(self.clock()), u=u)])[-NOTE_MAX:]
            self._cv.notify_all()
            return self._n

    def notes(self, run=None, after=0, wait=0):
        """after 다음 글들. 없으면 wait 초까지 기다림 → {run, next, items}. run 없음 = 처음 (지금 자리만).
        run 이 다름 = 뇌를 다시 켬 → 들고 있는 것부터. 다음에 after = next 로 부르면 그 앞은 받은 것."""
        with self._cv:
            self._app_seen()
            after = self._n if not run else min(after, self._n) if run == self.run else 0
            if run == self.run:
                self._got = max(self._got, after)
            self._turn += 1
            me = self._turn
            self._cv.notify_all()                       # 밀려난 기다림이 스스로 끝나게
            self._waiting += 1
            try:
                self._cv.wait_for(lambda: self._n > after or self._turn - me >= WAITERS, timeout=wait if run else 0)
            finally:
                self._waiting -= 1
            old = self.clock() - TTL
            return {"run": self.run, "next": self._n, "items": [x for x in self._notes if x["n"] > after and x["at"] > old]}

    # ---- 보내기 ----
    def send(self, sub, obj):
        """구독 하나에 글 하나 → 푸시 서버 응답 코드 (0 = 못 붙음). 없어진 구독 (404 · 410) 은 버림."""
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        try:
            body = encrypt(data, unb64u(sub["p256dh"]), unb64u(sub["auth"]))
            code = self.post(sub["endpoint"], body, {
                "Authorization": vapid(sub["endpoint"], self.key(), self.clock()), "TTL": str(TTL),
                "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream", "Urgency": "high"})
        except OSError as e:
            log.warning("폰 알림 못 보냄: %s", type(e).__name__)
            return 0
        if code in (404, 410):
            self.remove(sub["endpoint"])
            log.info("폰 알림 구독이 없어져서 버렸어요 (%d)", code)
        elif not 200 <= code < 300:
            log.warning("폰 알림 푸시 서버 답 %d", code)
        return code

    def post_all(self, subs, obj, state=None, n=0):
        """구독 모두에. 못 붙음 (0) · 429 · 5xx = 들고 있다 다시 (같은 세션의 새 글이 옛것을 밀어냄).
        n = 폰 앱 몫 순번: 앱이 붙어 있으면 폰 크롬은 쉬고 들고만 있음 → 앱이 안 가져가면 late 가 보냄."""
        now, live = self.clock(), n and self.app_live()
        for s in subs:
            k = (s["endpoint"], obj.get("sid"))
            if live and s.get("phone") is not False and urllib.parse.urlsplit(s["endpoint"]).hostname == CHROME:
                self._late[k] = [s, obj, state, now, now + LATE_GAP_S, n]
                continue
            code = self.send(s, obj)
            if code == 0 or code == 429 or code >= 500:
                self._late[k] = [s, obj, state, now, now + LATE_GAP_S, 0]
            else:
                self._late.pop(k, None)

    def late(self, states):
        """못 간 글 다시: 그 사이 상태가 바뀌었거나 (이미 답함) 너무 늦었거나 폰 앱이 받았거나 구독이 끊겼으면 버림."""
        now = self.clock()
        ends = {s["endpoint"] for s in self.subs()} if self._late else ()
        for k, x in list(self._late.items()):
            s, obj, state, at, due, n = x
            if (now - at > LATE_S or (state and states.get(obj.get("sid")) != state) or (n and self._got >= n)
                    or s["endpoint"] not in ends):
                self._late.pop(k, None)
            elif now >= due:
                code = self.send(s, obj)
                if code == 0 or code == 429 or code >= 500:
                    x[4] = now + LATE_GAP_S
                else:
                    self._late.pop(k, None)

    def ring(self, r):
        """종 (1.4.23): 켠 세션이 끝남 → 알림 설정과 상관없이 보냄. 이 끝은 tick 이 다시 안 보냄."""
        self._sent[(r["id"], "done", None)] = self.clock()
        obj, subs = self.line(r), self.subs()
        n = self.note(obj)
        if not subs:
            return 0
        threading.Thread(target=lambda: self.post_all(subs, obj, "done", n), name="hermes-ring", daemon=True).start()
        return len(subs)

    def test(self):
        live = self._waiting > 0                        # 지금 붙어 있는 앱만 「받음」 으로 셈
        self.note(TEST)
        out = [{"host": urllib.parse.urlsplit(s["endpoint"]).hostname, "code": self.send(s, TEST)} for s in self.subs()]
        return out + ([{"host": "폰 앱", "code": 201}] if live else [])

    # ---- 상태 보기 ----
    def events(self, rows):
        """지난번과 비교해 알릴 세션 줄들: 질문 · 멈춤 · 끝으로 바뀐 것. 로그인 · 한도 줄 (「어댑터:_」) 은 새로 생긴 것이 바뀐 것."""
        now, cur, out = self.clock(), {}, []
        for r in rows:
            sid = r.get("id")
            if not isinstance(sid, str):
                continue
            st, rid = r.get("state"), (r.get("req") or {}).get("id") if r.get("state") == "question" else None
            cur[sid] = (st, rid)
            if st == "question":
                k2 = (sid, rid)
                t0 = self._asked.setdefault(k2, now)
                if now - t0 >= AGAIN_S and k2 not in self._again:   # 10 분 넘게 안 받음 → 한 번 더
                    self._again.add(k2)
                    out.append(dict(r, _again=True))
                    continue
            was = (self._prev or {}).get(sid)
            if self._prev is None or (was is None and not sid.endswith(":_")) or was == (st, rid) or st not in HEAD:
                continue
            k = (sid, st, rid)
            if st == "done" and r.get("auto"):          # 저절로 뜬 세션 (1.6.2) = 질문 · 멈춤만, 끝은 직접 켠 것만
                continue
            if now - self._sent.get(k, -1e9) < REPEAT_S:
                continue
            self._sent[k] = now
            out.append(r)
        self._prev = cur
        self._sent = {k: t for k, t in self._sent.items() if now - t < REPEAT_S}
        live = {(sid, v[1]) for sid, v in cur.items() if v[0] == "question"}
        self._asked = {k: t for k, t in self._asked.items() if k in live}
        self._again &= live
        return out

    def line(self, r):
        st, req = r.get("state"), r.get("req") or {}
        if st == "question" and req.get("kind") == "perm":
            text = "허락 요청: " + str(req.get("desc") or req.get("tool") or "도구 쓰기")
            if req.get("what"):                        # 바뀔 내용 요약 (1.4.23)
                text += " · " + str(req["what"][0])
        elif st == "question":
            qs = [q for q in req.get("questions") or [] if isinstance(q, dict)]
            text = (qs[0].get("q") if qs else "") or r.get("note") or "답을 기다려요"
            if len(qs) > 1:
                text += " (질문 %d 개)" % len(qs)
        elif st == "stalled":
            text = r.get("note") or "PC 에서 봐 주세요"   # 멈춘 까닭 한 줄
        else:
            text = _summary(r.get("text") or r.get("note")) or "다 됐어요"   # text = 답 전체 (note 는 70 자로 잘림)
        title = (getattr(self.brain, "full", None) or {}).get(r["id"]) or r.get("title") or "Collo"
        return {"t": one_line(title, TITLE_N), "b": ("다시 · " if r.get("_again") else "") + HEAD[st] + " · " + one_line(text, BODY_N),
                "sid": r["id"]}

    def stall(self, subs):
        apps = getattr(self.brain, "devapps", None)
        cur = dict(apps.stalled()) if apps else {}
        new = [k for k, at in cur.items() if self._stall.get(k) != at]
        self._stall = cur
        for k in new:
            log.warning("회의 녹음 소리가 안 와요 %s", k)
            obj = {"t": "녹음이 멈춘 것 같아요", "b": "소리가 안 들어와요 · 눌러서 녹음 화면을 다시 켜 주세요", "sid": "meet"}
            self.post_all(subs, obj, None, self.note(obj))
        return len(new)

    def tick(self):
        subs = self.subs()
        try:
            self.stall(subs)
        except Exception:
            log.exception("녹음 멈춤 보기 실패")
        if not subs and not self.app_on():
            self._prev = None                           # 구독이 생기면 그때 상태부터 봄 (옛 변화를 몰아 보내지 않게)
            return 0
        rows = self.brain.state().get("sessions") or []
        found = self.events(rows)
        mode = (self.brain.settings() or {}).get("alerts")
        objs = [(self.line(r), r.get("state")) for r in found if not (mode == "off" or (mode == "important" and r.get("state") == "done"))]
        ns = [self.note(obj) for obj, _ in objs]        # 앱 몫 먼저 (푸시 서버가 느려도 안 늦게)
        self.late({r.get("id"): r.get("state") for r in rows})
        for (obj, st), n in zip(objs, ns):
            self.post_all(subs, obj, st, n)
        return len(objs)

    def loop(self, stop_ev):
        while not stop_ev.wait(EVERY):
            try:
                self.tick()
            except Exception:
                log.exception("폰 알림 상태 보기 실패")
