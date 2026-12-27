import src.llm as llm_mod


def test_cache_avoids_second_call(tmp_path, monkeypatch):
    monkeypatch.setattr(llm_mod, "CACHE_DIR", tmp_path)
    calls = []
    monkeypatch.setattr(llm_mod, "_call", lambda *a: calls.append(1) or "hello")
    assert llm_mod.llm("hi", provider="groq") == "hello"
    assert llm_mod.llm("hi", provider="groq") == "hello"
    assert len(calls) == 1
