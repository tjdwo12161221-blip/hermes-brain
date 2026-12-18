"""웹앱 화면 정적 검사 (4 차 「가상 기기 열기」). 서버 없이 hermes/web 파일만 읽음."""
import re
from html.parser import HTMLParser
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "hermes" / "web"


class Page(HTMLParser):
    """모든 시작 태그 (이름, 속성) + <a> 안 글."""

    def __init__(self):
        super().__init__()
        self.tags, self.links, self._a = [], [], None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags.append((tag, a))
        if tag == "a":
            self._a = {"attrs": a, "text": ""}
            self.links.append(self._a)

    def handle_endtag(self, tag):
        if tag == "a":
            self._a = None

    def handle_data(self, data):
        if self._a is not None:
            self._a["text"] += data


def page():
    p = Page()
    p.feed((WEB / "index.html").read_text(encoding="utf-8"))
    return p


def test_virtual_device_link():
    links = [x for x in page().links if x["attrs"].get("href") == "/device"]
    assert len(links) == 1
    a, text = links[0]["attrs"], links[0]["text"]
    assert a.get("id") == "c-virt"
    assert a.get("target") == "_blank" and "noopener" in (a.get("rel") or "").split()
    assert "hidden" in a                                    # 상태에 device 가 오기 전엔 숨김
    assert "가상 기기 열기" in text
    assert "기기 없이 이 PC 에서 Hermes 화면으로 써 보기" in text


def test_virtual_device_link_under_state():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    i_state, i_virt, i_ai = html.index('id="c-state"'), html.index('id="c-virt"'), html.index('id="c-ai"')
    assert i_state < i_virt < i_ai                          # 맨 위 「상태」 칸 바로 아래


def test_virtual_device_link_follows_state():
    js = (WEB / "app.js").read_text(encoding="utf-8")
    assert re.search(r'\$\("c-virt"\)\.hidden\s*=', js)
    assert "S.device === true" in js                        # 참일 때만 (없음 · 거짓이면 숨김)


def test_no_inline_handlers_or_style():
    # CSP: 인라인 이벤트 · 스타일 · javascript: 주소 금지
    for tag, a in page().tags:
        assert not any(k.startswith("on") for k in a), (tag, a)
        assert "style" not in a, (tag, a)
        assert not (a.get("href") or "").lower().startswith("javascript:"), (tag, a)
