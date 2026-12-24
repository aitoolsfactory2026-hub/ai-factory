import html
import json
import os
from pathlib import Path
import sys
import urllib.error
import urllib.parse
import urllib.request

API_KEY = os.environ.get("GEMINI_API_KEY", "").strip().strip('"').strip("'")
ALLOW_FALLBACK = os.environ.get("ALLOW_FALLBACK", "0").strip() == "1"
BASE_URL = "https://ai-factory.aitools-factory-2026.workers.dev"
API_BASE = "https://generativelanguage.googleapis.com/v1beta"
GSC_META_TAG = '<meta name="google-site-verification" content="1mmbBFFMbe9dlRIwhnGZ_e8xeiaHgXxVmvQfvHNljWQ" />'
BING_META_TAG = '<meta name="msvalidate.01" content="E3727327677823EAE5373C01C491229C" />'


def clean_url(value: str) -> str:
    s = str(value or "").strip()
    while s and s[0] in "[('\"":
        s = s[1:].strip()
    while s and s[-1] in "])'\"":
        s = s[:-1].strip()
    if s and not s.startswith(("https://", "http://")):
        return "#"
    return s or "#"


def list_generate_models(api_key: str) -> list[str]:
    q = urllib.parse.urlencode({"key": api_key})
    url = f"{API_BASE}/models?{q}"
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    models = []
    for item in data.get("models", []):
        name = str(item.get("name", "")).replace("models/", "").strip()
        methods = item.get("supportedGenerationMethods", [])
        if name and "generateContent" in methods and "tts" not in name and "image" not in name:
            models.append(name)

    preferred = [
        "gemini-2.5-flash",
        "gemini-3-flash-preview",
        "gemini-2.5-flash-lite",
        "gemini-3.1-flash-lite",
    ]
    ordered = [m for m in preferred if m in models]
    for m in models:
        if m not in ordered:
            ordered.append(m)
    return ordered


def call_gemini(topic: str, affiliates: dict, model: str) -> str:
    xtiles_url = clean_url(affiliates.get("xtiles", {}).get("url", ""))
    prompt = (
        f"Write a helpful English SEO comparison article about: {topic}. "
        f"Mention xTiles ({xtiles_url}) naturally. "
        "Return ONLY valid HTML fragments (h2, p, ul/li) without ```html fences or <html> tags."
    )
    payload = {"contents": [{"parts": [{"text": prompt}]}]}
    body = json.dumps(payload).encode("utf-8")

    safe_model = urllib.parse.quote(model.strip(), safe="-.")
    q = urllib.parse.urlencode({"key": API_KEY})
    url = f"{API_BASE}/models/{safe_model}:generateContent?{q}"

    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    candidates = data.get("candidates") or []
    if not candidates:
        raise RuntimeError(f"Empty candidates for {model}: {data}")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts).strip()
    if not text:
        raise RuntimeError(f"Empty text for {model}: {data}")

    return text.replace("```html", "").replace("```", "").strip()


def build_affiliate_box(affiliates: dict) -> str:
    items = []
    for key, info in affiliates.items():
        if not isinstance(info, dict):
            continue
        name = html.escape(str(info.get("name", key)))
        url = html.escape(clean_url(info.get("url", "#")))
        cat = html.escape(str(info.get("category", "")))
        suffix = f" ({cat})" if cat else ""
        items.append(f'<li><a href="{url}" rel="nofollow sponsored">{name}</a>{suffix}</li>')
    if not items:
        return ""
    return f"<hr><section><h2>Featured Tools</h2><ul>{''.join(items)}</ul></section>"


def main() -> None:
    if not API_KEY:
        print("ERROR: GEMINI_API_KEY is missing in build environment.", file=sys.stderr)
        sys.exit(1)

    out_dir = Path("dist")
    out_dir.mkdir(parents=True, exist_ok=True)

    affiliates = json.loads(Path("affiliates.json").read_text(encoding="utf-8"))
    topics = [
        line.strip()
        for line in Path("topics.txt").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not topics:
        print("ERROR: topics.txt is empty.", file=sys.stderr)
        sys.exit(1)

    models = list_generate_models(API_KEY)
    print("Available generateContent models:", models[:8])
    if not models:
        print("ERROR: No models with generateContent found for this API key.", file=sys.stderr)
        sys.exit(1)

    aff_box = build_affiliate_box(affiliates)
    links = []

    for i, topic in enumerate(topics, start=1):
        slug = f"post-{i}.html"
        content = None
        last_err = None

        for model in models[:4]:
            try:
                content = call_gemini(topic, affiliates, model)
                print(f"[{slug}] Generated with {model}")
                break
            except urllib.error.HTTPError as e:
                raw = e.read().decode("utf-8", errors="replace")
                last_err = f"HTTP {e.code} on {model}: {raw[:250]}"
                print(f"[{slug}] {last_err}")
            except Exception as e:
                last_err = f"Error on {model}: {e}"
                print(f"[{slug}] {last_err}")

        if content is None:
            if not ALLOW_FALLBACK:
                print(f"ERROR: Failed to generate {slug}. Last error: {last_err}", file=sys.stderr)
                sys.exit(1)
            content = f"<p>{html.escape(topic)}</p>"

        safe_topic = html.escape(topic)
        page_html = (
            "<!doctype html><html><head><meta charset='utf-8'>"
            f"<title>{safe_topic}</title>"
            "<style>body{font-family:system-ui,sans-serif;max-width:760px;margin:40px auto;padding:0 16px;line-height:1.6}</style>"
            "</head><body><main>"
            f"<h1>{safe_topic}</h1>{content}{aff_box}"
            "</main></body></html>"
        )
        (out_dir / slug).write_text(page_html, encoding="utf-8")
        links.append(f'<li><a href="/{slug}">{safe_topic}</a></li>')

    safe_base = html.escape(BASE_URL)
    gsc_meta = GSC_META_TAG.strip()
    bing_meta = BING_META_TAG.strip()
    index_html = (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"{gsc_meta}{bing_meta}"
        "<title>AI Factory</title>"
        "<style>body{font-family:system-ui,sans-serif;max-width:760px;margin:40px auto;padding:0 16px;line-height:1.6}</style>"
        "</head><body>"
        "<h1>AI Tools & SaaS Comparisons</h1>"
        f"<p>Base: {safe_base}</p><ul>{''.join(links)}</ul>"
        "</body></html>"
    )
    (out_dir / "index.html").write_text(index_html, encoding="utf-8")


if __name__ == "__main__":
    main()
