import re
import sqlite3
from pathlib import Path
from app.config import DB_PATH

FORBIDDEN_SQL = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|REPLACE|ATTACH|DETACH|PRAGMA)\b",
    re.I,
)

MAX_SQL_LENGTH = 4_000
MAX_RESULT_ROWS = 500
MAX_SQL_VM_STEPS = 1_000_000
ALLOWED_FUNCTIONS = {
    "abs", "avg", "cast", "coalesce", "count", "date", "group_concat",
    "ifnull", "instr", "length", "lower", "max", "min", "nullif", "round",
    "strftime", "substr", "sum", "trim", "upper",
}
ALLOWED_TABLES = {"claims", "providers"}

SCHEMA = """
Table claims:
- claim_id TEXT PRIMARY KEY
- provider_id TEXT
- claim_date TEXT
- amount REAL
- status TEXT; allowed values are exactly `Approved` and `Rejected`
- rejection_reason TEXT

Metric conventions:
- `status` values are exactly `Approved` and `Rejected`.
- For a rejection percentage use `ROUND(100.0 * SUM(CASE WHEN LOWER(status) = 'rejected' THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 2)`.
- For "top" or "highest" requests, include an explicit `ORDER BY` and `LIMIT` matching the requested count.
- Dates use ISO-8601 text (`YYYY-MM-DD`); use `strftime` for month or year groupings.

Table providers:
- provider_id TEXT PRIMARY KEY
- provider_name TEXT
- specialization TEXT
- city TEXT
"""

def generate_sql(question: str) -> str:
    from langchain_core.prompts import ChatPromptTemplate
    from app.llm import get_llm

    prompt = ChatPromptTemplate.from_messages([
        ("system", """You generate SQLite SELECT queries for a synthetic healthcare
operations database. Only generate ONE read-only SELECT query.
Never generate INSERT, UPDATE, DELETE, DROP, ALTER, CREATE, PRAGMA, or other
write/admin statements. Use only the tables and columns in the schema.
For text categories, compare case-insensitively. In particular, always write
`LOWER(status) = 'approved'` or `LOWER(status) = 'rejected'`; never compare
the `status` column directly to a string literal.
Return SQL only, with no markdown fences.

Schema:
{schema}"""),
        ("human", "{question}"),
    ])
    raw = get_llm().invoke(prompt.format_messages(schema=SCHEMA, question=question))
    sql = raw.content.strip()
    sql = re.sub(r"^```(?:sql)?\s*", "", sql, flags=re.I)
    sql = re.sub(r"\s*```$", "", sql).strip()
    return normalize_status_comparisons(sql)


def normalize_status_comparisons(sql: str) -> str:
    """Make generated equality checks agree with the canonical status values.

    This is a narrow corrective guard for a frequent LLM variation such as
    ``status = 'rejected'`` against the stored value ``Rejected``.
    """
    pattern = re.compile(
        r"\b((?:[A-Za-z_][A-Za-z0-9_]*\.)?status)\s*=\s*'(approved|rejected)'",
        re.I,
    )
    return pattern.sub(
        lambda match: f"LOWER({match.group(1)}) = '{match.group(2).lower()}'",
        sql,
    )

def is_safe_select(sql: str) -> bool:
    if not isinstance(sql, str) or len(sql) > MAX_SQL_LENGTH:
        return False
    normalized = sql.strip()
    if normalized.endswith(";"):
        normalized = normalized[:-1].strip()
    return (
        normalized.lower().startswith(("select", "with"))
        and not FORBIDDEN_SQL.search(normalized)
        and ";" not in normalized
    )

def _readonly_authorizer(action, arg1, arg2, _database, _trigger):
    """Allow only reads and a small, predictable set of SQLite functions."""
    if action == sqlite3.SQLITE_SELECT:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ:
        return sqlite3.SQLITE_OK if arg1 in ALLOWED_TABLES else sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_FUNCTION:
        function = (arg2 or "").lower()
        return sqlite3.SQLITE_OK if function in ALLOWED_FUNCTIONS else sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_DENY

def execute_readonly(sql: str):
    if not is_safe_select(sql):
        raise ValueError("Only a single read-only SELECT query is allowed.")

    uri = f"file:{Path(DB_PATH).resolve()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    try:
        conn.row_factory = sqlite3.Row
        conn.set_authorizer(_readonly_authorizer)
        steps = 0

        def stop_expensive_query():
            nonlocal steps
            steps += 1_000
            return 1 if steps > MAX_SQL_VM_STEPS else 0

        conn.set_progress_handler(stop_expensive_query, 1_000)
        rows = conn.execute(sql).fetchmany(MAX_RESULT_ROWS + 1)
        if len(rows) > MAX_RESULT_ROWS:
            raise ValueError(f"Query returned more than {MAX_RESULT_ROWS} rows. Add filters or aggregation.")
        return [dict(row) for row in rows]
    except sqlite3.DatabaseError as exc:
        raise ValueError("The generated query is not permitted or could not be executed safely.") from exc
    finally:
        conn.close()
