# HealthOps AI

Agentic AI assistant for healthcare operations knowledge and synthetic claims analytics.

## Live demo

[Open HealthOps AI](http://13.210.133.59)

## What it demonstrates

- LangChain-based LLM integration
- LangGraph stateful routing
- RAG over healthcare operations documents
- SQL analytics over synthetic claims data
- PII redaction and prompt-injection checks
- Human approval before SQL execution
- Role-based access control
- Audit logging and request tracking
- Basic automated evaluation
- Streamlit UI + FastAPI API
- Docker / Docker Compose deployment

> This project uses synthetic data and public/synthetic documents. It is an operations and knowledge demonstration, not a medical diagnosis system and does not claim HIPAA compliance.

## Architecture

```text
                         User
                           │
                           ▼
                   Input Guardrails
                           │
                           ▼
                  LangGraph Router
                  ┌────────┼─────────┐
                  │        │         │
                  ▼        ▼         ▼
             Document    Data      General
             Question   Question   Question
                  │        │         │
                  ▼        ▼         ▼
               Chroma   SQL Generation  LLM
              Retrieval      │
                  │          ▼
                  │     SQL Validation
                  │          │
                  │          ▼
                  │     Human Approval
                  │          │
                  │          ▼
                  │     Read-only SQLite
                  │          │
                  └────┬─────┘
                       ▼
                 Final Answer
                       │
                       ▼
              Sources / SQL / Result

        ───────────────────────────────────
        Audit events • Request IDs • Latency
        Errors • Approval events • Execution
