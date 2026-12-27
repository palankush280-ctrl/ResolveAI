"""Split a markdown policy file into chunks, one per '## ' section.
Long sections are split further by paragraph. Pure Python, easy to test."""
from dataclasses import dataclass

MAX_CHARS = 1200


@dataclass
class Chunk:
    id: str
    text: str
    source: str   # file name, used for citations
    section: str


def chunk_markdown(text: str, source: str) -> list[Chunk]:
    title = source
    sections: list[tuple[str, list[str]]] = []
    current = ("Overview", [])
    for line in text.splitlines():
        if line.startswith("# "):
            title = line[2:].strip()
        elif line.startswith("## "):
            if current[1]:
                sections.append(current)
            current = (line[3:].strip(), [])
        else:
            current[1].append(line)
    if current[1]:
        sections.append(current)

    chunks: list[Chunk] = []
    for heading, lines in sections:
        body = "\n".join(lines).strip()
        if not body:
            continue
        parts, buf = [], ""
        for para in body.split("\n\n"):
            if buf and len(buf) + len(para) > MAX_CHARS:
                parts.append(buf)
                buf = ""
            buf = f"{buf}\n\n{para}".strip()
        if buf:
            parts.append(buf)
        for i, part in enumerate(parts):
            chunks.append(Chunk(
                id=f"{source}:{heading}:{i}",
                text=f"{title} - {heading}\n{part}",
                source=source,
                section=heading))
    return chunks
