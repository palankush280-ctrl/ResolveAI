"""One wrapper for every LLM call. Agents never talk to a provider directly.
Switch providers with LLM_PROVIDER in .env. Responses are cached on disk so
re-running tests does not burn your free-tier quota."""
import hashlib
import json
import os
import time

from src.config import CACHE_DIR


def _call(provider: str, system: str, prompt: str, json_mode: bool) -> str:
    if provider == "groq":
        from groq import Groq
        client = Groq(api_key=os.environ["GROQ_API_KEY"])
        kwargs = {"response_format": {"type": "json_object"}} if json_mode else {}
        r = client.chat.completions.create(
            model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
            messages=[{"role": "system", "content": system},
                      {"role": "user", "content": prompt}],
            temperature=0, **kwargs)
        return r.choices[0].message.content

    if provider == "gemini":
        from google import genai
        client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
        cfg = {"system_instruction": system, "temperature": 0}
        if json_mode:
            cfg["response_mime_type"] = "application/json"
        r = client.models.generate_content(
            model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
            contents=prompt, config=cfg)
        return r.text

    if provider == "ollama":
        import requests
        body = {"model": os.getenv("OLLAMA_MODEL", "qwen2.5:3b"), "stream": False,
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": prompt}],
                "options": {"temperature": 0}}
        if json_mode:
            body["format"] = "json"
        r = requests.post("http://localhost:11434/api/chat", json=body, timeout=120)
        r.raise_for_status()
        return r.json()["message"]["content"]

    raise ValueError(f"Unknown provider: {provider}")


def cache_key(prompt: str, system: str = "", provider: str | None = None,
              json_mode: bool = False) -> str:
    provider = provider or os.getenv("LLM_PROVIDER", "groq")
    return hashlib.sha256(f"{provider}|{json_mode}|{system}|{prompt}".encode()).hexdigest()


def is_cached(prompt: str, system: str = "", provider: str | None = None,
              json_mode: bool = False) -> bool:
    """Lets the benchmark skip rate-limit pacing for answers that cost no quota."""
    return (CACHE_DIR / f"{cache_key(prompt, system, provider, json_mode)}.json").exists()


def llm(prompt: str, system: str = "", provider: str | None = None,
        json_mode: bool = False) -> str:
    provider = provider or os.getenv("LLM_PROVIDER", "groq")
    CACHE_DIR.mkdir(exist_ok=True)
    cache_file = CACHE_DIR / f"{cache_key(prompt, system, provider, json_mode)}.json"
    if cache_file.exists():
        return json.loads(cache_file.read_text())["out"]

    last_err = None
    for attempt in range(4):
        try:
            out = _call(provider, system, prompt, json_mode)
            cache_file.write_text(json.dumps({"out": out}))
            return out
        except Exception as e:  # rate limits, network blips
            last_err = e
            time.sleep(2 ** attempt)
    raise RuntimeError(f"LLM failed after retries: {last_err}")
