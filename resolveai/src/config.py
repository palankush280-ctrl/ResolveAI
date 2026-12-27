import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
POLICY_DIR = ROOT / "data" / "policies"
CHROMA_DIR = Path(os.getenv("CHROMA_DIR", ROOT / ".chroma"))
CACHE_DIR = ROOT / ".cache"

EMBED_MODEL = "BAAI/bge-small-en-v1.5"
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
TOP_K = 4

# Below this similarity the policy search is treated as "nothing relevant found".
# 0.0 = off. Calibrate it: run `python -m src.ask` on relevant and irrelevant questions,
# compare the printed top_score values, then set RETRIEVAL_MIN_SCORE in .env.
MIN_RETRIEVAL_SCORE = float(os.getenv("RETRIEVAL_MIN_SCORE", "0.0"))
