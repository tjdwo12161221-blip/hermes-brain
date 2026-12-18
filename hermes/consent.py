"""제미나이 켤 때 동의 (hermes gemini on|off). 웹앱 전까지는 명령줄에서 y 로 받음."""

WARNING = "제미나이를 기기에서 묻지 않고 실행하게 켭니다. 다른 앱이 agy 를 감싸 쓰는 것을 Google 이 계정 제재 사유로 볼 수도 있어요."


def gemini_on(cfg, ask=input, say=print) -> bool:
    """경고를 보여 주고 y · yes 면 동의 켬 → 켰나. 그 밖의 답 (빈 값 포함) 은 그대로 둠."""
    say(WARNING)
    if ask("켤까요? (y/N) ").strip().lower() not in ("y", "yes"):
        return False
    cfg.set_agent("gemini", consent=True)
    return True


def gemini_off(cfg) -> None:
    cfg.set_agent("gemini", consent=False)
