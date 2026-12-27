"""Week 1 eval: does retrieval bring back the right policy file? No LLM needed.
Run: python -m evals.week1_retrieval_eval"""
import json

from src.config import ROOT
from src.rag.retriever import retrieve


def main(k: int = 4) -> None:
    rows = [json.loads(l) for l in (ROOT / "data" / "eval_tickets.jsonl").read_text().splitlines()]
    hit1 = hitk = 0
    misses = []
    for r in rows:
        files = [h["source"] for h in retrieve(r["ticket"], k=k)]
        if files[0] == r["must_cite"]:
            hit1 += 1
        if r["must_cite"] in files:
            hitk += 1
        else:
            misses.append((r["id"], r["ticket"], r["must_cite"], files))
    n = len(rows)
    print(f"Tickets: {n}")
    print(f"Top-1 hit rate: {hit1}/{n} = {hit1/n:.0%}")
    print(f"Top-{k} hit rate: {hitk}/{n} = {hitk/n:.0%}")
    for m in misses:
        print("MISS", m)


if __name__ == "__main__":
    main()
