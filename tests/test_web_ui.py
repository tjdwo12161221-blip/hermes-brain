"""웹앱 화면 정적 검사. 서버 없이 hermes/web 파일만 읽음 (화면 동작은 tools/check_web.py 가 브라우저로)."""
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


def test_loader_page():
    # 1.2: 화면은 React (web-src 빌드). index.html 은 그릇 하나 + 빌드 파일 둘만 부름
    tags = page().tags
    assert ("div", {"id": "root"}) in tags
    assert ("link", {"rel": "stylesheet", "href": "/web/app.css"}) in tags
    assert ("script", {"type": "module", "src": "/web/app.js"}) in tags
    assert [t for t, _ in tags].count("script") == 1


def test_no_inline_handlers_or_style():
    # CSP: 인라인 이벤트 · 스타일 · javascript: 주소 금지
    for tag, a in page().tags:
        assert not any(k.startswith("on") for k in a), (tag, a)
        assert "style" not in a, (tag, a)
        assert not (a.get("href") or "").lower().startswith("javascript:"), (tag, a)
