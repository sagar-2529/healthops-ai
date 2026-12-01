"""Read-only, pre-defined analytics for the Streamlit operations dashboard."""

from typing import Any

from app.sql import execute_readonly


def dashboard_snapshot() -> dict[str, list[dict[str, Any]] | dict[str, Any]]:
    """Load safe aggregate metrics without sending dashboard SQL through the LLM."""
    totals = execute_readonly(
        """
        SELECT
            COUNT(*) AS total_claims,
            SUM(CASE WHEN LOWER(status) = 'approved' THEN 1 ELSE 0 END) AS approved_claims,
            SUM(CASE WHEN LOWER(status) = 'rejected' THEN 1 ELSE 0 END) AS rejected_claims,
            ROUND(SUM(amount), 2) AS total_amount,
            ROUND(AVG(amount), 2) AS average_claim_amount
        FROM claims
        """
    )[0]

    monthly = execute_readonly(
        """
        SELECT
            strftime('%Y-%m', claim_date) AS month,
            COUNT(*) AS claim_count,
            ROUND(SUM(amount), 2) AS claim_amount,
            SUM(CASE WHEN LOWER(status) = 'rejected' THEN 1 ELSE 0 END) AS rejected_claims
        FROM claims
        GROUP BY strftime('%Y-%m', claim_date)
        ORDER BY month
        """
    )
    rejection_reasons = execute_readonly(
        """
        SELECT
            COALESCE(NULLIF(rejection_reason, ''), 'Unspecified') AS rejection_reason,
            COUNT(*) AS claim_count
        FROM claims
        WHERE LOWER(status) = 'rejected'
        GROUP BY COALESCE(NULLIF(rejection_reason, ''), 'Unspecified')
        ORDER BY claim_count DESC, rejection_reason
        """
    )
    providers = execute_readonly(
        """
        SELECT
            p.provider_name,
            p.specialization,
            p.city,
            COUNT(c.claim_id) AS claim_count,
            ROUND(COALESCE(SUM(c.amount), 0), 2) AS claim_amount,
            SUM(CASE WHEN LOWER(c.status) = 'rejected' THEN 1 ELSE 0 END) AS rejected_claims,
            ROUND(
                100.0 * SUM(CASE WHEN LOWER(c.status) = 'rejected' THEN 1 ELSE 0 END)
                / NULLIF(COUNT(c.claim_id), 0),
                2
            ) AS rejection_rate
        FROM providers AS p
        LEFT JOIN claims AS c ON c.provider_id = p.provider_id
        GROUP BY p.provider_id, p.provider_name, p.specialization, p.city
        ORDER BY claim_amount DESC, p.provider_name
        LIMIT 20
        """
    )
    return {
        "totals": totals,
        "monthly": monthly,
        "rejection_reasons": rejection_reasons,
        "providers": providers,
    }
