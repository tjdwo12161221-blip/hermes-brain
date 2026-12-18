from hermes import plugins


def test_load_calls_register(tmp_path):
    d = tmp_path / "plugins"
    d.mkdir()
    (d / "good.py").write_text("def register(brain):\n    brain.append('good')\n", encoding="utf-8")
    (d / "bad.py").write_text("raise RuntimeError('x')\n", encoding="utf-8")
    (d / "_skip.py").write_text("def register(b):\n    b.append('skip')\n", encoding="utf-8")
    got = []
    names = plugins.load([d, tmp_path / "없음"], got)
    assert names == ["good"] and got == ["good"]
