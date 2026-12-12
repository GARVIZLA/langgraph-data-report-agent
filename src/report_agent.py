import argparse
from datetime import datetime
import html
import pathlib
import re
from dotenv import load_dotenv
from src.graph import build_report_graph

def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", text.strip().lower()).strip("_")
    return slug[:50] or "executive_report"

def _md_to_plain_text(md: str) -> str:
    text = re.sub(r"^#{1,6}\s+", "", md, flags=re.MULTILINE)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"`(.+?)`", r"\1", text)
    return text.strip() + "\n"

def _md_to_html(md: str, title: str, lang: str = "en") -> str:
    lines = md.splitlines()
    body: list[str] = []
    for line in lines:
        s = line.strip()
        if s.startswith("### "):
            body.append(f"<h3>{html.escape(s[4:])}</h3>")
        elif s.startswith("## "):
            body.append(f"<h2>{html.escape(s[3:])}</h2>")
        elif s.startswith("# "):
            body.append(f"<h1>{html.escape(s[2:])}</h1>")
        elif s == "---":
            body.append("<hr>")
        elif s.startswith(("* ", "- ")):
            item = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html.escape(s[2:]))
            body.append(f"<li>{item}</li>")
        elif s:
            para = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html.escape(s))
            body.append(f"<p>{para}</p>")
    content = "\n".join(body)
    return f"<!doctype html><html lang='{lang}'><head><meta charset='utf-8'><title>{html.escape(title)}</title><style>body{{font-family:Segoe UI,Arial,sans-serif;max-width:860px;margin:40px auto;padding:0 24px;line-height:1.6;color:#1f2937}}h1{{color:#0f172a;border-bottom:2px solid #2563eb;padding-bottom:8px}}h2{{color:#1e3a8a;margin-top:28px}}li{{margin:6px 0}}hr{{border:none;border-top:1px solid #e5e7eb;margin:24px 0}}</style></head><body>{content}</body></html>"

def _save_bundle(out_dir: pathlib.Path, base_name: str, md_text: str, title: str, lang: str) -> tuple[pathlib.Path, pathlib.Path, pathlib.Path]:
    md_path = out_dir / f"{base_name}.md"
    txt_path = out_dir / f"{base_name}.txt"
    html_path = out_dir / f"{base_name}.html"
    md_path.write_text(md_text, encoding="utf-8")
    txt_path.write_text(_md_to_plain_text(md_text), encoding="utf-8")
    html_path.write_text(_md_to_html(md_text, title, lang=lang), encoding="utf-8")
    return md_path, txt_path, html_path

def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Generate an executive analytics report using LangGraph + PostgreSQL.")
    parser.add_argument("topic", nargs="?", default="Summarize revenue performance, top products, and order status trends.", help="Analytics topic or business question")
    parser.add_argument("--output-dir", default="reports", help="Directory where reports are saved")
    args = parser.parse_args()

    graph = build_report_graph()
    final_state = graph.invoke({
        "topic": args.topic,
        "schema_summary": "",
        "plan": "",
        "sql_query": "",
        "query_result_markdown": "",
        "error_message": "",
        "retries": 0,
        "report_markdown": "",
        "report_markdown_es": "",
    })

    out_dir = pathlib.Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base_name = f"{timestamp}_{_slugify(args.topic)}"

    en_paths = _save_bundle(out_dir, base_name, final_state["report_markdown"], args.topic, "en")
    es_paths = _save_bundle(out_dir, f"{base_name}_es", final_state["report_markdown_es"], args.topic, "es")

    print("=== SQL EXECUTED ===")
    print(final_state.get("sql_query", ""))
    print("\n=== REPORTS SAVED (EN) ===")
    print(f"MD: {en_paths[0]} | TXT: {en_paths[1]} | HTML: {en_paths[2]}")
    print("\n=== REPORTS SAVED (ES) ===")
    print(f"MD: {es_paths[0]} | TXT: {es_paths[1]} | HTML: {es_paths[2]}")

if __name__ == "__main__":
    main()
