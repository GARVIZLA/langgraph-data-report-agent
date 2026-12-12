import os
import re
from typing import Any
import pandas as pd
import psycopg2

FORBIDDEN_KEYWORDS = re.compile(r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|GRANT|REVOKE|COPY|EXECUTE)\b", re.IGNORECASE)

def get_connection():
    db_url = os.getenv("DATABASE_URL")
    if not db_url:
        raise ValueError("DATABASE_URL is not set in environment variables.")
    return psycopg2.connect(db_url)

def validate_read_only_sql(sql: str) -> str:
    cleaned = sql.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:sql)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE).strip()
    if not cleaned:
        raise ValueError("Empty SQL query generated.")
    if FORBIDDEN_KEYWORDS.search(cleaned):
        raise ValueError("Forbidden SQL keyword detected. Only read-only SELECT/CTE queries are allowed.")
    first_token = cleaned.split()[0].upper()
    if first_token not in ("SELECT", "WITH"):
        raise ValueError(f"Unsupported SQL statement start: {first_token}. Only SELECT or WITH is allowed.")
    return cleaned

def get_schema_summary(schemas: tuple[str, ...] = ("public", "dw_ecommerce")) -> str:
    query = """
    SELECT table_schema, table_name, column_name, data_type
    FROM information_schema.columns
    WHERE table_schema = ANY(%s)
    ORDER BY table_schema, table_name, ordinal_position;
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, (list(schemas),))
            rows: list[tuple[Any, ...]] = cur.fetchall()
    if not rows:
        return "No tables found in inspected schemas."
    grouped: dict[str, list[str]] = {}
    for schema, table, col, dtype in rows:
        key = f"{schema}.{table}"
        grouped.setdefault(key, []).append(f"{col} ({dtype})")
    return "\n".join(f"- {tbl}: {", ".join(cols)}" for tbl, cols in grouped.items())

def run_read_only_query(sql: str) -> pd.DataFrame:
    safe_sql = validate_read_only_sql(sql)
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY;")
        return pd.read_sql_query(safe_sql, conn)
