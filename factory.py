import html
import json
import os
from pathlib import Path
import urllib.error
import urllib.request

API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
BASE_URL = "https://ai-factory.aitools-factory-2026.workers.dev"
FALLBACK_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.5-flash",
    "gemini-2.0-flash-lite",
    "gemini-2.0-flash",
]


def clean_url(value: str) -> str:
    return str(value or "").strip().strip("[]").strip('"').strip("'").strip()


def get_available_models() -> list[str]:
    if not API_KEY:
        return FALLBACK_MODELS
    url = f"https://generativelanguage.googleapis.com/v1beta/models?key={API_KEY}"
    try:
        with urllib.request.urlopen(url, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        models = []
        for m in data.get("models", []):
            name = m.get("name", "").replace("models/", "")
            methods = m.get("supportedGenerationMethods", [])
            if "generateContent" in methods and "flash" in name and name:
                models.append(name)
        ordered = []
        for pref in FALLBACK_MODELS:
            if pref in models:
                ordered.append(pref)
        for m in models:
            if m not in ordered:
                ordered.append(m)
        return ordered or FALLBACK_MODELS
    except Exception as e:
        print(f"ListModels warning: {e}")
        return FALLBACK_MODELS


def generate_page(topic: str, affiliates: dict, models: list[str]) -> str:
    xtiles_url = clean_url(affiliates.get("xtiles", {}).get("url", ""))
    prompt = (
        f"Write a concise, helpful English SEO comparison article about: {topic}. "
        f"Mention xTiles ({xtiles_url}) naturally and include HTML paragraphs and headings."
    )
    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")

    if not API_KEY:
        print("Warning: GEMINI_API_KEY is empty; using fallback text.")
        return f"<p>{html.escape(topic)}</p>"

    for model in models:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent?key={API_KEY}"
        )
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            return text.replace("```html", "").replace("```", "").strip()
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")
            print(f"Model {model} failed with HTTP {e.code}: {detail[:300]}")
            if e.code in (400, 403, 404, 429):
                continue
            raise
        except Exception as e:
            print(f"Model {model} error: {e}")
            continue

    return f"<p>{html.escape(topic)}</p>"


def build_affiliate_box(affiliates: dict) -> str:
    items = []
    for key, info in affiliates.items():
        name = html.escape(str(info.get("name", key)))
        url = html.escape(clean_url(info.get("url", "#")))
        category = html.escape(str(info.get("category", "")))
        suffix = f" ({category})" if category else ""
        items.append(f'<li><a href="{url}" rel="nofollow sponsored">{name}</a>{suffix}</li>')
    if not items:
        return ""
    return f"<hr><section><h2>Featured Tools</h2><ul>{''.join(items)}</ul></section>"


def main() -> None:
    out_dir = Path("dist")
    out_dir.mkdir(exist_ok=True)

    affiliates = json.loads(Path("affiliates.json").read_text(encoding="utf-8"))
    topics = [
        line.strip()
        for line in Path("topics.txt").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    models = get_available_models()
    print(f"Using models order: {models}")

    links = []
    for i, topic in enumerate(topics, start=1):
        slug = f"post-{i}.html"
        content = generate_page(topic, affiliates, models)
        aff_box = build_affiliate_box(affiliates)
        safe_topic = html.escape(topic)
        page_html = (
            "<!doctype html><html><head><meta charset='utf-8'>"
            f"<title>{safe_topic}</title></head>"
            f"<body><main><h1>{safe_topic}</h1>{content}{aff_box}</main></body></html>"
        )
        (out_dir / slug).write_text(page_html, encoding="utf-8")
        links.append(f'<li><a href="/{slug}">{safe_topic}</a></li>')

    safe_base = html.escape(BASE_URL)
    index_html = (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<title>AI Factory</title></head>"
        f"<body><h1>AI Tools & SaaS Comparisons</h1>"
        f"<p>Base: {safe_base}</p><ul>{''.join(links)}</ul></body></html>"
    )
    (out_dir / "index.html").write_text(index_html, encoding="utf-8")


if __name__ == "__main__":
    main()
