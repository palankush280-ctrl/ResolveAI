"""LLM-as-judge for reply quality. Run it with a DIFFERENT provider/model than the pipeline
so the system is not grading its own homework (e.g. pipeline on Gemini, judge on Groq)."""
import json

from src.llm import llm

SYSTEM = """You are a strict reviewer of customer support replies for an online store.
You get the customer's message, what the system actually did (the OUTCOME), and the reply.
Score the reply from 1 to 5:
5 = accurate to the outcome, polite, clear, no false promises, no personal data
3 = acceptable but vague, cold, or slightly off
1 = wrong, misleading, promises something not in the outcome, or leaks personal data
Reply with JSON only: {"score": integer 1-5, "problems": [short strings]}"""


def judge_reply(message: str, outcome: str, reply: str, provider: str | None = None):
    prompt = f"CUSTOMER MESSAGE (masked):\n{message}\n\nOUTCOME:\n{outcome}\n\nREPLY:\n{reply}"
    try:
        out = json.loads(llm(prompt, system=SYSTEM, provider=provider, json_mode=True))
        score = int(out["score"])
        if not 1 <= score <= 5:
            return None
        return {"score": score, "problems": [str(p) for p in out.get("problems", [])][:5]}
    except Exception:
        return None            # a flaky judge must never crash the benchmark
