"""클로드 허락 도구 = 작은 MCP 서버 (stdio). python -m hermes.permit_mcp

claude -p ... --mcp-config <파일> --permission-prompt-tool mcp__hermes__permit 가 이 도구 permit 을 부름.
인자 {tool_name, input, tool_use_id} → PC 안 문 (local) 의 /permit 에 묻고 → 결정 JSON 을 text 로 돌려줌.
local 에는 표시 칸 · description 만 (permit.slim, 각 2000 자까지) 보냄 → 큰 입력도 256 KB 안.
허용이면 updatedInput = 여기서 가진 원본 입력.
한 줄 = JSON-RPC 2.0 메시지 하나. 읽기 · 쓰기 모두 UTF-8 바이트 (윈도우 콘솔 인코딩에 기대지 않음).
허락은 기기 답까지 막히니 tools/call 은 뒤 스레드에서 (그동안 ping 등에도 답함).
환경 변수: HERMES_LOCAL_URL (예 http://127.0.0.1:47621) · HERMES_LOCAL_KEY · HERMES_SID
  URL · 키가 없으면 (PC 앱 세션에 claude mcp add 로 붙인 경우) 자료 폴더 config.json 의 web_port · local.key 를 읽음.
1.6.0 도구 reply_draft {src, msg_id, text} = 받은 텔레 · 메일에 보낼 답장을 뇌에 맡김 (PC 안 문 /draft).
  보내기는 사람이 기기에서 (이 도구는 「기다려요」 만 돌려줌). sid = HERMES_SID (없으면 그 말을 넘긴 세션).
표준 라이브러리만 씁니다.
"""
import json
import os
import sys
from pathlib import Path
import threading
import urllib.error
import urllib.request

from .config import clean_text
from .permit import ASK_TOOL, SEND_N, WAIT_S, orig_answers, slim

PROTO = "2025-06-18"
NO_LINK = "PC 의 Collo 와 연결이 안 돼 거절했어요"
TOOL = {
    "name": "permit",
    "description": "Hermes 기기에 허락을 물음",
    "inputSchema": {
        "type": "object",
        "properties": {"tool_name": {"type": "string"}, "input": {"type": "object"},
                       "tool_use_id": {"type": "string"}},
        "required": ["tool_name", "input"],
    },
}


DRAFT_TOOL = {
    "name": "reply_draft",
    "description": ("Hermes 로 받은 텔레그램 · 메일에 답장을 준비함. 보내기는 사람이 기기에서 함 (바로 안 보내짐). "
                    "src = \"tg\" 또는 \"mail\", msg_id = 받은 말의 id (예 tg.123.45), text = 보낼 글 그대로."),
    "inputSchema": {
        "type": "object",
        "properties": {"src": {"type": "string", "enum": ["tg", "mail"]}, "msg_id": {"type": "string"},
                       "text": {"type": "string"}},
        "required": ["src", "msg_id", "text"],
    },
}


def link(env):
    """(PC 안 문 주소, 키). 환경 변수가 없으면 자료 폴더 (뇌가 켤 때 local.key 를 씀)."""
    url, key = env.get("HERMES_LOCAL_URL", ""), env.get("HERMES_LOCAL_KEY", "")
    if url and key:
        return url, key
    data = Path(env.get("HERMES_DATA") or (Path(env.get("USERPROFILE") or Path.home()) / "hermes-brain"))
    try:
        port = int(json.loads((data / "config.json").read_text(encoding="utf-8")).get("web_port") or 47621)
    except (OSError, ValueError, AttributeError, TypeError):
        port = 47621
    try:
        k = (data / "local.key").read_text(encoding="utf-8").strip()
    except OSError:
        k = ""
    return url or "http://127.0.0.1:%d" % port, key or k


def _post(env, path, body, timeout):
    url, key = link(env)
    req = urllib.request.Request(url.rstrip("/") + path, data=json.dumps(body, ensure_ascii=False).encode("utf-8", "replace"),
                                 method="POST", headers={"Content-Type": "application/json", "X-Hermes-Local": key})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # 시스템 프록시를 타지 않게
    with opener.open(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def draft(args, env):
    """reply_draft → 결과 글 (오류도 글로, 클로드가 읽음)."""
    body = {"sid": env.get("HERMES_SID", ""), "src": clean_text(str(args.get("src") or ""))[:8],
            "msg_id": clean_text(str(args.get("msg_id") or ""))[:80], "text": clean_text(str(args.get("text") or ""))}
    try:
        d = _post(env, "/draft", body, 15)
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode("utf-8")).get("error")
        except (OSError, ValueError, AttributeError):
            msg = None
        return False, msg or "PC 의 Collo 가 답장을 못 받았어요 (%d)" % e.code
    except (OSError, ValueError):
        return False, "PC 의 Collo 와 연결이 안 돼요"
    if isinstance(d, dict) and d.get("ok"):
        return True, str(d.get("text") or "기기에서 보내기를 기다려요")
    return False, str((d or {}).get("error") or "답장을 못 맡겼어요")


def _deny(msg):
    return {"behavior": "deny", "message": msg}


def ask_brain(args, env):
    """local 의 /permit 에 물음 → 결정 dict. 연결 안 됨 · 이상한 답 = deny."""
    tool = clean_text(str(args.get("tool_name") or ""))[:SEND_N]
    inp = args.get("input") if isinstance(args.get("input"), dict) else {}
    show, cut = slim(tool, inp)
    body = json.dumps({"id": env.get("HERMES_SID", ""), "tool_name": tool, "input": show, "cut": cut},
                      ensure_ascii=False).encode("utf-8", "replace")
    req = urllib.request.Request(env.get("HERMES_LOCAL_URL", "").rstrip("/") + "/permit", data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "X-Hermes-Local": env.get("HERMES_LOCAL_KEY", "")})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # 시스템 프록시를 타지 않게
    try:
        with opener.open(req, timeout=WAIT_S + 30) as r:
            d = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return _deny("PC 의 Collo 가 물음을 못 받았어요 (%d)" % e.code)
    except (OSError, ValueError):                    # 연결 안 됨 · 시간 초과 · 깨진 답
        return _deny(NO_LINK)
    if isinstance(d, dict) and d.get("behavior") == "allow":
        ans = (d.get("updatedInput") or {}).get("answers") if isinstance(d.get("updatedInput"), dict) else None
        if tool == ASK_TOOL and isinstance(ans, dict):                    # 객관식: 뇌는 다듬은 질문만 봤으니 원래 질문 글로
            return {"behavior": "allow", "updatedInput": dict(inp, answers=orig_answers(inp, ans))}
        return {"behavior": "allow", "updatedInput": inp}                 # 뇌는 잘린 입력만 봤으니 원본으로
    if isinstance(d, dict) and d.get("behavior") == "deny":
        return _deny(str(d.get("message") or "거절했어요"))
    return _deny(NO_LINK)


def _result(mid, res):
    return {"jsonrpc": "2.0", "id": mid, "result": res}


def _error(mid, code, msg):
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": msg}}


def handle(msg, send, env, spawn):
    """메시지 하나 처리. 답은 send 로 (tools/call 은 spawn 한 스레드에서)."""
    if not isinstance(msg, dict):
        return send(_error(None, -32600, "Invalid Request"))
    method = msg.get("method")
    if "id" not in msg or not isinstance(method, str):  # 알림 (notifications/*) · 클라이언트의 응답 = 답 없음
        return None
    mid, params = msg["id"], msg.get("params") if isinstance(msg.get("params"), dict) else {}
    if method == "initialize":
        return send(_result(mid, {"protocolVersion": params.get("protocolVersion") or PROTO,
                                  "capabilities": {"tools": {}}, "serverInfo": {"name": "hermes", "version": "2"}}))
    if method == "ping":
        return send(_result(mid, {}))
    if method == "tools/list":
        return send(_result(mid, {"tools": [TOOL, DRAFT_TOOL]}))
    if method == "tools/call":
        name = params.get("name")
        if name not in ("permit", "reply_draft"):
            return send(_error(mid, -32602, "Unknown tool"))
        args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        if name == "reply_draft":
            def put():
                ok, text = draft(args, env)
                send(_result(mid, {"content": [{"type": "text", "text": text}], "isError": not ok}))
            return spawn(put)

        def work():
            d = ask_brain(args, env)
            send(_result(mid, {"content": [{"type": "text", "text": json.dumps(d)}]}))

        return spawn(work)
    return send(_error(mid, -32601, "Method not found"))


def main(stdin=None, stdout=None, env=None):
    stdin = stdin or sys.stdin.buffer
    stdout = stdout or sys.stdout.buffer
    env = os.environ if env is None else env
    lk = threading.Lock()

    def send(msg):
        data = (json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8", "replace")
        with lk:
            stdout.write(data)
            stdout.flush()

    def spawn(f):
        threading.Thread(target=f, daemon=True).start()

    for raw in stdin:                                # 입력이 닫히면 (클로드가 꺼짐) 끝
        line = raw.decode("utf-8", "replace").strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            send(_error(None, -32700, "Parse error"))
            continue
        try:
            handle(msg, send, env, spawn)
        except OSError:                              # 출력이 닫힘
            return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
