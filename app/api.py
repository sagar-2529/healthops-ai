import time
import uuid

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.approvals import create_approval, consume_approval
from app.audit import record_event
from app.auth import Principal, require_roles
from app.graph import run_query, sql_execute_node
from app.guardrails import validate_input

app = FastAPI(title="HealthOps AI API", version="1.0.0")


@app.middleware("http")
async def request_metrics(request: Request, call_next):
    request_id = str(uuid.uuid4())
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        record_event("system", "http_request", request_id=request_id, path=request.url.path, status_code=500, latency_ms=round((time.perf_counter() - started) * 1000, 2))
        raise
    response.headers["X-Request-ID"] = request_id
    record_event("system", "http_request", request_id=request_id, path=request.url.path, status_code=response.status_code, latency_ms=round((time.perf_counter() - started) * 1000, 2))
    return response

class QueryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=4_000)
    company_id: str | None = Field(default=None, min_length=1, max_length=100)
    document_ids: list[str] = Field(default_factory=list, max_length=100)


class ApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approval_id: str = Field(min_length=1, max_length=100)

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/query")
def query(request: QueryRequest, principal: Principal = Depends(require_roles("viewer", "analyst", "approver", "admin"))):
    allowed, clean, pii = validate_input(request.query)
    if not allowed:
        raise HTTPException(status_code=400, detail=clean)

    if request.document_ids and not request.company_id:
        raise HTTPException(status_code=400, detail="A company workspace is required when selecting documents.")

    result = run_query(
        clean,
        actor=principal.username,
        company_id=request.company_id,
        document_ids=request.document_ids or None,
    )
    payload = {
        "query": clean,
        "pii_detected": pii,
        "intent": result.get("intent"),
        "tool_used": result.get("tool_used"),
        "answer": result.get("answer"),
        "citations": result.get("citations", []),
        "sql_query": result.get("sql_query"),
        "requires_approval": result.get("requires_approval", False),
        "sql_result": result.get("sql_result"),
        "error": result.get("error"),
    }
    if result.get("requires_approval") and result.get("sql_query"):
        payload["approval_id"] = create_approval(
            clean, result["sql_query"], actor=principal.username
        )
        record_event(principal.username, "sql_prepared", query=clean, sql_query=result["sql_query"], approval_id=payload["approval_id"])
    return payload


@app.post("/query/approve")
def approve_query(request: ApprovalRequest, principal: Principal = Depends(require_roles("approver", "admin"))):
    pending = consume_approval(request.approval_id)
    if pending is None:
        record_event(principal.username, "sql_approval_failed", approval_id=request.approval_id, reason="not_found_or_expired")
        raise HTTPException(status_code=404, detail="Approval was not found or has expired.")

    record_event(principal.username, "sql_approved", approval_id=request.approval_id, query=pending.query, sql_query=pending.sql_query)
    result = sql_execute_node({"user_query": pending.query, "sql_query": pending.sql_query, "actor": principal.username})
    if result.get("error"):
        record_event(principal.username, "sql_execution_failed", approval_id=request.approval_id, error=result["error"])
        raise HTTPException(status_code=400, detail=result["error"])
    record_event(principal.username, "sql_executed", approval_id=request.approval_id, sql_query=pending.sql_query, row_count=len(result.get("sql_result", [])))
    return {
        "query": pending.query,
        "tool_used": "sql",
        "sql_query": pending.sql_query,
        "sql_result": result.get("sql_result"),
        "answer": result.get("answer"),
    }
