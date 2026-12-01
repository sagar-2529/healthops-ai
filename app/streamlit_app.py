"""Streamlit workspace for HealthOps AI's assistant and operations views."""

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from app.analytics import dashboard_snapshot
from app.approvals import list_pending_approvals
from app.audit import event_type_counts, list_events, record_event
from app.auth import AUTH_ENABLED, principal_from_api_key
from app.config import DOCS_DIR
from app.graph import run_query, sql_execute_node
from app.guardrails import validate_input
from app.rag import document_catalog, ingest_documents, normalize_company_id


st.set_page_config(page_title="HealthOps AI", page_icon="🏥", layout="wide")


def initialize_state() -> None:
    st.session_state.setdefault("pending", None)
    st.session_state.setdefault("pending_query", "")
    st.session_state.setdefault("messages", [])
    st.session_state.setdefault("workspace", "Assistant")


def company_label(company_id: str) -> str:
    return "Shared library" if company_id == "shared" else company_id.replace("-", " ").title()


def clear_assistant_context() -> None:
    """Do not leave an old company's conversation or SQL approval on screen."""
    st.session_state.messages = []
    st.session_state.pending = None
    st.session_state.pending_query = ""


def add_message(role: str, content: str, citations: list[str] | None = None, tool: str | None = None) -> None:
    st.session_state.messages.append(
        {"role": role, "content": content, "citations": citations or [], "tool": tool}
    )


def render_answer(content: str, citations: list[str] | None = None, tool: str | None = None) -> None:
    st.write(content)
    if citations:
        st.markdown("**Sources**")
        for citation in citations:
            st.write(f"- {citation}")
    if tool:
        st.caption(f"Tool: {tool}")


def render_assistant(principal, document_scope: dict[str, object]) -> None:
    st.header("Operations assistant", divider="gray")
    active_company = document_scope.get("company_id")
    selected_documents = document_scope.get("document_ids", [])
    if active_company:
        st.caption(
            f"Policy scope: {company_label(str(active_company))} · "
            f"{len(selected_documents)} selected document(s)"
        )
    else:
        st.caption("Ask about uploaded policies or synthetic claims analytics.")

    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            render_answer(message["content"], message["citations"], message["tool"])

    query = st.chat_input("Ask about policies or claims analytics...", key="assistant_query")
    if not query:
        return

    allowed, clean, pii = validate_input(query)
    if not allowed:
        st.error(clean)
        return

    add_message("user", clean)
    with st.chat_message("user"):
        st.write(clean)
        if pii:
            st.caption("Sensitive information was redacted before processing.")

    with st.chat_message("assistant"):
        with st.status("Routing your request", expanded=False) as status:
            result = run_query(
                clean,
                actor=principal.username,
                company_id=str(active_company) if active_company else None,
                document_ids=list(selected_documents),
            )
            status.update(label="Request processed", state="complete")

        if result.get("requires_approval"):
            if principal.role not in {"analyst", "approver", "admin"}:
                st.error("Your role is not allowed to prepare data queries.")
                record_event(principal.username, "sql_prepare_denied", query=clean)
                add_message("assistant", "Your role is not allowed to prepare data queries.")
                return
            st.session_state.pending = result
            st.session_state.pending_query = clean
            waiting_message = "This data query is ready for human approval below."
            st.info(waiting_message)
            add_message("assistant", waiting_message, tool="sql")
            return

        if result.get("error"):
            st.error(result["error"])
            add_message("assistant", result["error"])
            return

        answer = result.get("answer", "No answer returned.")
        citations = result.get("citations", [])
        tool = result.get("tool_used")
        render_answer(answer, citations, tool)
        add_message("assistant", answer, citations, tool)


def render_streamlit_approval(principal) -> None:
    result = st.session_state.pending
    if not result:
        return

    with st.container(border=True):
        st.subheader("SQL approval required")
        st.warning("Review this exact read-only SQL before allowing it to run.")
        st.code(result.get("sql_query", ""), language="sql")
        approve_col, reject_col = st.columns(2)
        with approve_col:
            approved = st.button(
                "Approve and execute", icon=":material/check_circle:", width="stretch", key="approve_sql"
            )
        with reject_col:
            rejected = st.button(
                "Reject query", icon=":material/cancel:", width="stretch", key="reject_sql"
            )

        if approved:
            if principal.role not in {"approver", "admin"}:
                st.error("Your role is not allowed to approve SQL queries.")
                record_event(principal.username, "sql_approval_denied", sql_query=result.get("sql_query"))
                return
            record_event(principal.username, "sql_approved", sql_query=result.get("sql_query"), channel="streamlit")
            final = sql_execute_node({**result, "actor": principal.username})
            st.session_state.pending = None
            if final.get("error"):
                st.error(final["error"])
                add_message("assistant", final["error"])
            else:
                answer = final.get("answer", "No answer returned.")
                citations = final.get("citations", [])
                render_answer(answer, citations, "sql")
                add_message("assistant", answer, citations, "sql")
            st.rerun()

        if rejected:
            st.session_state.pending = None
            record_event(principal.username, "sql_rejected", sql_query=result.get("sql_query"), channel="streamlit")
            add_message("assistant", "SQL query rejected. No database operation was executed.")
            st.info("SQL query rejected. No database operation was executed.")
            st.rerun()


@st.cache_data(ttl=60, show_spinner="Loading claims analytics...")
def load_analytics() -> dict:
    return dashboard_snapshot()


def render_analytics() -> None:
    st.header("Claims analytics", divider="gray")
    st.caption("Read-only operational metrics from the synthetic claims dataset.")
    data = load_analytics()
    totals = data["totals"]
    total_claims = int(totals["total_claims"] or 0)
    approved_claims = int(totals["approved_claims"] or 0)
    rejected_claims = int(totals["rejected_claims"] or 0)
    approval_rate = (approved_claims / total_claims * 100) if total_claims else 0

    metrics = st.columns(4)
    metrics[0].metric("Total claims", f"{total_claims:,}", border=True)
    metrics[1].metric("Approval rate", f"{approval_rate:.1f}%", border=True)
    metrics[2].metric("Rejected claims", f"{rejected_claims:,}", border=True)
    metrics[3].metric("Claims value", f"${float(totals['total_amount'] or 0):,.0f}", border=True)

    monthly = pd.DataFrame(data["monthly"])
    reasons = pd.DataFrame(data["rejection_reasons"])
    providers = pd.DataFrame(data["providers"])
    first, second = st.columns(2)
    with first:
        with st.container(border=True):
            st.subheader("Claims volume over time")
            st.line_chart(monthly, x="month", y="claim_count", alt="Monthly synthetic claims volume over time")
    with second:
        with st.container(border=True):
            st.subheader("Rejection reasons")
            st.bar_chart(reasons, x="rejection_reason", y="claim_count", horizontal=True, alt="Rejected claims grouped by rejection reason")

    with st.container(border=True):
        st.subheader("Provider-level trends")
        st.dataframe(
            providers,
            hide_index=True,
            column_config={
                "claim_amount": st.column_config.NumberColumn("Claims value", format="$%.2f"),
                "rejection_rate": st.column_config.NumberColumn("Rejection rate", format="%.2f%%"),
            },
            alt="Top providers by total synthetic claim value",
        )


def render_documents(principal) -> None:
    st.header("Document ingestion", divider="gray")
    st.caption("Upload public policy PDFs. The file is chunked, embedded, and added to the Chroma RAG index.")
    if principal.role != "admin":
        st.warning("Only administrators can upload and index policy documents.")
        return

    with st.form("document_upload"):
        uploaded_file = st.file_uploader("Policy PDF", type=["pdf"])
        company_name = st.text_input(
            "Company workspace",
            placeholder="For example, Acme Health",
            help="PDFs in different company workspaces are never mixed during RAG retrieval.",
        )
        replace_existing = st.checkbox("Replace a document with the same filename")
        submitted = st.form_submit_button("Upload and build index", icon=":material/upload_file:", width="stretch")

    if submitted:
        if uploaded_file is None:
            st.error("Select a PDF before starting ingestion.")
        else:
            filename = Path(uploaded_file.name).name
            contents = uploaded_file.getvalue()
            if not company_name.strip():
                st.error("Enter the company workspace for this PDF.")
            elif b"%PDF-" not in contents[:1024]:
                st.error("The uploaded file is not a valid PDF.")
            else:
                try:
                    company_id = normalize_company_id(company_name)
                    target = DOCS_DIR / company_id / filename
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if target.exists() and not replace_existing:
                        st.error("A document with this filename already exists in this company workspace. Enable replacement to overwrite it.")
                        return
                    target.write_bytes(contents)
                    with st.spinner("Chunking the PDF and updating the retrieval index..."):
                        chunk_count = ingest_documents()
                    record_event(
                        principal.username,
                        "document_ingested",
                        company_id=company_id,
                        document=filename,
                        indexed_chunks=chunk_count,
                    )
                    st.success(f"Indexed {filename} for {company_label(company_id)}. The RAG collection now contains {chunk_count} refreshed chunks.")
                except Exception as exc:
                    record_event(principal.username, "document_ingestion_failed", document=filename)
                    st.error(f"The PDF could not be indexed: {exc}")

    indexed_documents = document_catalog()
    with st.container(border=True):
        st.subheader("Available source documents")
        if indexed_documents:
            document_frame = pd.DataFrame(indexed_documents)
            document_frame["company"] = document_frame["company_id"].map(company_label)
            st.dataframe(
                document_frame[["company", "source", "size_kb"]],
                hide_index=True,
                alt="Policy documents grouped by company workspace",
            )
        else:
            st.info("No PDF documents are available yet.")


def render_governance(principal) -> None:
    st.header("Approval and audit dashboard", divider="gray")
    st.caption("Review pending API approvals and the durable audit trail for this deployment.")
    if principal.role not in {"approver", "admin"}:
        st.warning("Only approvers and administrators can access governance data.")
        return

    pending = list_pending_approvals()
    audit_counts = event_type_counts()
    audit_events = list_events(limit=100)
    total_events = sum(item["event_count"] for item in audit_counts)
    metrics = st.columns(3)
    metrics[0].metric("Pending API approvals", len(pending), border=True)
    metrics[1].metric("Audit events", total_events, border=True)
    metrics[2].metric("Current role", principal.role.title(), border=True)

    if st.session_state.pending:
        st.info("A Streamlit SQL query is also waiting for approval in this session.")
        render_streamlit_approval(principal)

    left, right = st.columns(2)
    with left:
        with st.container(border=True):
            st.subheader("Pending API approvals")
            if pending:
                st.dataframe(pd.DataFrame(pending), hide_index=True, alt="Unexpired SQL approvals created through the API")
            else:
                st.info("No unexpired API approvals are waiting.")
    with right:
        with st.container(border=True):
            st.subheader("Audit events by type")
            if audit_counts:
                st.bar_chart(pd.DataFrame(audit_counts), x="event_type", y="event_count", horizontal=True, alt="Audit event counts grouped by event type")
            else:
                st.info("No audit events have been recorded yet.")

    with st.container(border=True):
        st.subheader("Recent audit trail")
        if audit_events:
            audit_frame = pd.DataFrame(audit_events)
            audit_frame["payload"] = audit_frame["payload"].map(lambda payload: json.dumps(payload, sort_keys=True))
            st.dataframe(audit_frame, hide_index=True, alt="Most recent audit events for the HealthOps AI deployment")
        else:
            st.info("No audit events have been recorded yet.")


initialize_state()
if AUTH_ENABLED:
    with st.sidebar:
        api_key = st.text_input("Access key", type="password", key="api_key")
    principal = principal_from_api_key(api_key)
    if principal is None:
        st.info("Enter a valid access key to use HealthOps AI.")
        st.stop()
else:
    principal = principal_from_api_key(None)

with st.sidebar:
    st.title("HealthOps AI")
    st.caption(f"Signed in as {principal.username} · {principal.role}")
    workspace_options = ["Assistant", "Analytics", "Documents", "Governance"]
    selected_workspace = st.segmented_control("Workspace", workspace_options, default=st.session_state.workspace, key="workspace_selector")
    st.session_state.workspace = selected_workspace or "Assistant"
    st.divider()
    st.subheader("Document scope")
    catalog = document_catalog()
    company_options = sorted({str(item["company_id"]) for item in catalog})
    document_scope: dict[str, object] = {"company_id": None, "document_ids": []}
    if company_options:
        previous_company = st.session_state.get("company_scope")
        if previous_company not in company_options:
            st.session_state.pop("company_scope", None)
        selected_company = st.selectbox(
            "Active company",
            company_options,
            format_func=company_label,
            key="company_scope",
            on_change=clear_assistant_context,
        )
        available_documents = [
            item for item in catalog if item["company_id"] == selected_company
        ]
        document_names = {
            str(item["document_id"]): str(item["source"])
            for item in available_documents
        }
        selected_document_ids = st.multiselect(
            "PDFs to search",
            options=list(document_names),
            default=list(document_names),
            format_func=lambda document_id: document_names[document_id],
            key=f"company_documents_{selected_company}",
            on_change=clear_assistant_context,
            help="Only the selected PDFs are searched for policy and document questions.",
        )
        # Revalidate widget data before it becomes a retrieval filter.
        valid_document_ids = set(document_names)
        selected_document_ids = [
            document_id
            for document_id in selected_document_ids
            if document_id in valid_document_ids
        ]
        document_scope = {
            "company_id": selected_company,
            "document_ids": selected_document_ids,
        }
        st.caption(f"{len(selected_document_ids)} of {len(document_names)} PDFs selected")
    else:
        st.info("Upload a company PDF to create a document workspace.")
    st.divider()
    st.subheader("Capabilities")
    st.write("• Policy RAG over PDFs")
    st.write("• Read-only claims analytics")
    st.write("• LangGraph routing")
    st.write("• PII and injection safeguards")
    st.write("• Human approval and audit trail")
    st.divider()
    st.caption("Demo only — synthetic data, not clinical or medical advice.")

workspace = st.session_state.workspace
if workspace == "Assistant":
    render_assistant(principal, document_scope)
    render_streamlit_approval(principal)
elif workspace == "Analytics":
    render_analytics()
elif workspace == "Documents":
    render_documents(principal)
else:
    render_governance(principal)
