from functools import lru_cache

import chromadb
from sentence_transformers import SentenceTransformer

from src.config import CHROMA_DIR, EMBED_MODEL, QUERY_PREFIX, TOP_K


@lru_cache(maxsize=1)
def _model() -> SentenceTransformer:
    return SentenceTransformer(EMBED_MODEL)


@lru_cache(maxsize=1)
def _collection():
    return chromadb.PersistentClient(path=str(CHROMA_DIR)).get_collection("policies")


def retrieve(query: str, k: int = TOP_K) -> list[dict]:
    emb = _model().encode([QUERY_PREFIX + query], normalize_embeddings=True)
    res = _collection().query(query_embeddings=emb.tolist(), n_results=k)
    out = []
    for doc, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0]):
        out.append({"text": doc, "source": meta["source"],
                    "section": meta["section"], "score": round(1 - dist, 3)})
    return out
