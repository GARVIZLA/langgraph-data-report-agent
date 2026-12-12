import os
from typing import Any, TypedDict
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from langgraph.graph import END, START, StateGraph
from src.db import get_schema_summary, run_read_only_query

class ReportState(TypedDict):
    topic: str
    schema_summary: str
    plan: str
    sql_query: str
    query_result_markdown: str
    error_message: str
    retries: int
    report_markdown: str
    report_markdown_es: str

def _extract_text(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text", "")))
            elif isinstance(item, str):
                parts.append(item)
        return "\n".join(parts).strip()
    return str(content).strip()

def _invoke_llm(prompt_system: str, prompt_user: str) -> str:
    messages = [SystemMessage(content=prompt_system), HumanMessage(content=prompt_user)]
    groq_key = os.getenv("GROQ_API_KEY")
    gemini_key = os.getenv("GEMINI_API_KEY")
    groq_model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    gemini_model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    errors: list[str] = []
    if groq_key:
        try:
            llm = ChatGroq(model=groq_model, temperature=0, api_key=groq_key)
            return _extract_text(llm.invoke(messages).content)
        except Exception as exc:
            errors.append(f"Groq ({groq_model}) error: {exc}")
    if gemini_key:
        try:
            llm = ChatGoogleGenerativeAI(model=gemini_model, temperature=0, google_api_key=gemini_key)
            return _extract_text(llm.invoke(messages).content)
        except Exception as exc:
            errors.append(f"Gemini ({gemini_model}) error: {exc}")
    raise RuntimeError("No LLM succeeded. Details: " + " | ".join(errors) if errors else "Set GROQ_API_KEY or GEMINI_API_KEY in .env")

def plan_node(state: ReportState) -> dict:
    schema_summary = state.get("schema_summary") or get_schema_summary()
    plan = _invoke_llm(
        "You are a senior data analyst planning an executive SQL analytics report. Be concise and structured.",
        f"Topic/Question: {state['topic']}\n\nAvailable Database Schema:\n{schema_summary}\n\nOutline the key KPIs, dimensions, and analytical steps needed."
    )
    return {"schema_summary": schema_summary, "plan": plan, "retries": 0, "error_message": ""}

def generate_sql_node(state: ReportState) -> dict:
    retry_context = ""
    if state.get("error_message"):
        retry_context = f"\nPrevious SQL attempt failed with error:\n{state['error_message']}\nPrevious SQL:\n{state.get('sql_query', '')}\nFix the query so it runs cleanly in PostgreSQL."
    sql = _invoke_llm(
        "You write strictly read-only PostgreSQL SELECT or WITH queries. Return ONLY raw SQL with no markdown fences and no explanation.",
        f"Topic: {state['topic']}\nPlan: {state['plan']}\nSchema:\n{state['schema_summary']}{retry_context}"
    )
    return {"sql_query": sql.strip()}

def execute_sql_node(state: ReportState) -> dict:
    try:
        df = run_read_only_query(state["sql_query"])
        if df.empty:
            md_table = "*Query returned 0 rows.*"
        else:
            md_table = df.head(30).to_markdown(index=False)
        return {"query_result_markdown": md_table, "error_message": ""}
    except Exception as exc:
        next_retries = int(state.get("retries", 0)) + 1
        return {"error_message": str(exc), "retries": next_retries}

def _route_after_sql(state: ReportState) -> str:
    if state.get("error_message") and state.get("retries", 0) <= 2:
        return "retry_sql"
    return "write_report"

def write_report_node(state: ReportState) -> dict:
    if state.get("error_message"):
        report = (
            f"# Executive Data Report: {state['topic']}\n\n"
            f"## Execution Status\nCould not complete SQL execution after retries.\n\n"
            f"**Last Error:** `{state['error_message']}`\n\n"
            f"**Last SQL Attempt:**\n```sql\n{state.get('sql_query', '')}\n```\n"
        )
        return {"report_markdown": report}
    report = _invoke_llm(
        "You are a sharp business data analyst writing a clean, executive-ready Markdown report based strictly on query results. Never invent numbers.",
        f"Topic: {state['topic']}\n\nPlan:\n{state['plan']}\n\nSQL Executed:\n```sql\n{state['sql_query']}\n```\n\nQuery Results:\n{state['query_result_markdown']}\n\nWrite sections: # Executive Summary, ## Key Metrics & Findings, ## Risks & Caveats, ## Actionable Recommendations."
    )
    return {"report_markdown": report}

def translate_es_node(state: ReportState) -> dict:
    report_es = _invoke_llm(
        "Eres un analista de datos senior. Traduce el siguiente reporte ejecutivo en Markdown a un español profesional, claro y natural para dirección, manteniendo exactamente la misma estructura Markdown, cifras y nombres de estados SQL sin alterar ningún dato.",
        state["report_markdown"]
    )
    return {"report_markdown_es": report_es}

def build_report_graph():
    builder = StateGraph(ReportState)
    builder.add_node("plan", plan_node)
    builder.add_node("generate_sql", generate_sql_node)
    builder.add_node("execute_sql", execute_sql_node)
    builder.add_node("write_report", write_report_node)
    builder.add_node("translate_es", translate_es_node)
    builder.add_edge(START, "plan")
    builder.add_edge("plan", "generate_sql")
    builder.add_edge("generate_sql", "execute_sql")
    builder.add_conditional_edges("execute_sql", _route_after_sql, {"retry_sql": "generate_sql", "write_report": "write_report"})
    builder.add_edge("write_report", "translate_es")
    builder.add_edge("translate_es", END)
    return builder.compile()
