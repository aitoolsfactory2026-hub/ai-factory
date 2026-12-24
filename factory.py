import json
import os
from pathlib import Path
import urllib.request

API_KEY = os.environ.get("GEMINI_API_KEY", "")
BASE_URL = "https://ai-factory.aitools-factory-2026.workers.dev"

def generate_page(topic: str, affiliates: dict) -> str:
    prompt = (
        f"Write a concise, helpful English SEO comparison article about: {topic}. "
        f"Mention xTiles ({affiliates['xtiles']['url']}) naturally and include HTML paragraphs and headings."
    )
    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={API_KEY}"
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["candidates"][0]["content"]["parts"][0]["text"]

def main():
    out_dir = Path("dist")
    out_dir.mkdir(exist_ok=True)
    affiliates = json.loads(Path("affiliates.json").read_text(encoding="utf-8"))
    topics = [line.strip() for line in Path("topics.txt").read_text(encoding="utf-8").splitlines() if line.strip()]

    links = []
    for i, topic in enumerate(topics, start=1):
        slug = f"post-{i}.html"
        content = generate_page(topic, affiliates) if API_KEY else f"<p>{topic}</p>"
        html = f"<!doctype html><html><head><meta charset='utf-8'><title>{topic}</title></head><body><h1>{topic}</h1>{content}</body></html>"
        (out_dir / slug).write_text(html, encoding="utf-8")
        links.append(f'<li><a href="/{slug}">{topic}</a></li>')

    index_html = (
        f"<!doctype html><html><head><meta charset='utf-8'><title>AI Factory</title></head>"
        f"<body><h1>AI Tools & SaaS Comparisons</h1><p>Base: {BASE_URL}</p><ul>{''.join(links)}</ul></body></html>"
    )
    (out_dir / "index.html").write_text(index_html, encoding="utf-8")

if __name__ == "__main__":
    main()
