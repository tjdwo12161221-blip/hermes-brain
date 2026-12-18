import pytest

from hermes import config, consent


class Talk:
    """가짜 입력 · 출력: 받은 질문과 보여 준 글을 모아 둠."""

    def __init__(self, answer):
        self.answer, self.asked, self.said = answer, [], []

    def ask(self, prompt):
        self.asked.append(prompt)
        return self.answer

    def say(self, text):
        self.said.append(text)


def cfg(tmp_path):
    return config.Config(tmp_path / "config.json")


@pytest.mark.parametrize("answer", ["y", "yes", "Y", " YES "])
def test_yes_turns_on(tmp_path, answer):
    c, t = cfg(tmp_path), Talk(answer)
    assert consent.gemini_on(c, ask=t.ask, say=t.say) is True
    assert t.said == [consent.WARNING]
    assert t.asked == ["켤까요? (y/N) "]
    assert config.Config(tmp_path / "config.json").agent("gemini")["consent"] is True


@pytest.mark.parametrize("answer", ["n", "", "no", "네"])
def test_other_answers_keep_off(tmp_path, answer):
    c, t = cfg(tmp_path), Talk(answer)
    assert consent.gemini_on(c, ask=t.ask, say=t.say) is False
    assert t.said == [consent.WARNING]
    assert c.agent("gemini")["consent"] is False
    assert not (tmp_path / "config.json").exists()          # 안 켜면 파일도 안 건드림


def test_no_keeps_existing_consent(tmp_path):
    c = cfg(tmp_path)
    c.set_agent("gemini", consent=True)
    assert consent.gemini_on(c, ask=Talk("n").ask, say=Talk("").say) is False
    assert c.agent("gemini")["consent"] is True               # n = 그대로 (끄는 건 off)


def test_off(tmp_path):
    c = cfg(tmp_path)
    c.set_agent("gemini", consent=True)
    assert consent.gemini_off(c) is None
    assert config.Config(tmp_path / "config.json").agent("gemini") == {"on": True, "consent": False}


def test_warning_text():
    assert "Google" in consent.WARNING and "agy" in consent.WARNING
