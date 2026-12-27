from pathlib import Path

from src.rag.chunking import chunk_markdown

POLICIES = Path(__file__).resolve().parent.parent / "data" / "policies"


def test_sections_become_chunks():
    text = "# Title\n\n## A\nalpha text\n\n## B\nbeta text\n"
    chunks = chunk_markdown(text, "x.md")
    assert [c.section for c in chunks] == ["A", "B"]
    assert all(c.source == "x.md" for c in chunks)
    assert "Title - A" in chunks[0].text


def test_every_policy_file_produces_chunks():
    files = list(POLICIES.glob("*.md"))
    assert files
    for f in files:
        assert chunk_markdown(f.read_text(encoding="utf-8"), f.name)
