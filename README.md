# LangGraph Data Report Agent

Autonomous analytics reporting agent built with LangGraph, Python, PostgreSQL (Neon), and dual-LLM support (Groq primary with Google Gemini fallback) that plans queries, validates read-only SQL, self-corrects execution errors, and exports structured bilingual (EN/ES) executive reports in Markdown, plain text, and HTML.

## Graph Architecture

```
[START] --> [plan_node] --> [generate_sql_node] --> [execute_sql_node]
                                 ^                         |
                                 |--- (retry <= 2) --------+
                                                           |
        [END] <-- [translate_es_node] <-- [write_report_node]
```

## Project Structure

- `src/db.py`: Read-only SQL guardrails (`SELECT` / `WITH` enforcement, blocking `INSERT`/`UPDATE`/`DELETE`/`DROP`), schema inspection, and Neon PostgreSQL execution.
- `src/graph.py`: LangGraph `StateGraph` implementation with query planning, self-correction loop, executive report synthesis, and Spanish translation node.
- `src/report_agent.py`: CLI entry point that runs the workflow and saves bilingual (`EN` and `ES`) report bundles (`.md`, `.txt`, `.html`) under `reports/`.
- `reports/`: Output directory for generated report bundles (git-ignored except `.gitkeep`).

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python3 -m src.report_agent "Analyze revenue, top categories, and order fulfillment rates."
```
