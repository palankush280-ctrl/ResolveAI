"""Build the vector index from data/policies. Run: python -m src.rag.ingest"""
import chromadb
from sentence_transformers import SentenceTransformer

from src.config import CHROMA_DIR, EMBED_MODEL, POLICY_DIR
from src.rag.chunking import chunk_markdown


def main() -> None:
    chunks = []
    for f in sorted(POLICY_DIR.glob("*.md")):
        chunks += chunk_markdown(f.read_text(encoding="utf-8"), f.name)
    print(f"{len(chunks)} chunks from {len(list(POLICY_DIR.glob('*.md')))} files")

    model = SentenceTransformer(EMBED_MODEL)
    embeddings = model.encode([c.text for c in chunks], normalize_embeddings=True)

    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    try:
        client.delete_collection("policies")
    except Exception:
        pass
    col = client.create_collection("policies", metadata={"hnsw:space": "cosine"})
    col.add(ids=[c.id for c in chunks],
            documents=[c.text for c in chunks],
            embeddings=embeddings.tolist(),
            metadatas=[{"source": c.source, "section": c.section} for c in chunks])
    print("Index built.")


if __name__ == "__main__":
    main()
