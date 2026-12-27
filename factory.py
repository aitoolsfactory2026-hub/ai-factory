import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

DIST_DIR = Path("dist")
TOPICS_FILE = Path("topics.txt")
AFFILIATES_FILE = Path("affiliates.json")
SITE_URL = "https://ai-factory.aitools-factory-2026.workers.dev"

MODELS = [
    "gemini-3.1-flash-lite",
    "gemini-flash-latest",
]

API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()


def load_topics() -> list[str]:
    if not TOPICS_FILE.exists():
        return []
    return [
        line.strip()
        for line in TOPICS_FILE.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


def load_affiliates() -> dict:
    if not AFFILIATES_FILE.exists():
        return {}
    try:
        return json.loads(AFFILIATES_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def call_gemini(model: str, topic: str, timeout: int = 25) -> str | None:
    if not API_KEY:
        return None
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent?key={API_KEY}"
    )
    prompt = (
        f"Write a concise English HTML comparison page (<main>...</main>) for: {topic}. "
        f"Include 3 <li> items and a link back to {SITE_URL}."
    )
    payload = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        parts = data["candidates"][0]["content"]["parts"]
        text = "".join(p.get("text", "") for p in parts).strip()
        return text or None
    except urllib.error.HTTPError as e:
        if e.code == 429:
            time.sleep(3)
        print(f"[{topic}] HTTP {e.code} on {model}")
        return None
    except Exception as e:
        print(f"[{topic}] Error on {model}: {e}")
        return None


def build_html(topic: str, body_content: str | None) -> str:
    safe_topic = topic.replace("&", "&").replace("<", "<").replace(">", ">")
    inner = body_content or (
        f"<main><h1>{safe_topic}</h1>"
        f"<p>Comparison overview and affiliate resources.</p>"
        f'<p><a href="{SITE_URL}/">Back to AI Factory Hub</a></p></main>'
    )
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n<head>\n'
        '  <meta charset="UTF-8" />\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1.0" />\n'
        f"  <title>{safe_topic}</title>\n"
        "</head>\n<body>\n"
        f"  {inner}\n"
        "</body>\n</html>\n"
    )


def main() -> None:
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    topics = load_topics()
    _ = load_affiliates()

    for idx, topic in enumerate(topics, start=1):
        out_file = DIST_DIR / f"post-{idx}.html"
        if out_file.exists():
            continue

        generated = None
        for model in MODELS:
            generated = call_gemini(model, topic)
            if generated:
                break

        if not generated:
            print(f"SKIP {out_file.name}: generation failed, keeping build alive.")
            continue

        out_file.write_text(build_html(topic, generated), encoding="utf-8")


if __name__ == "__main__":
    main()
