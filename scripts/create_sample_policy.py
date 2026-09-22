from pathlib import Path
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet

ROOT = Path(__file__).resolve().parents[1]
out = ROOT / "data" / "documents" / "sample_claims_policy.pdf"

doc = SimpleDocTemplate(str(out), pagesize=A4)
styles = getSampleStyleSheet()
story = [
    Paragraph("Sample Claims Operations Policy", styles["Title"]),
    Paragraph("Synthetic demonstration document — not a real healthcare policy.", styles["Italic"]),
    Spacer(1, 12),
    Paragraph("1. Claim Resubmission", styles["Heading2"]),
    Paragraph(
        "A rejected claim may be resubmitted when the rejection reason has been corrected. "
        "The operations team should review the rejection reason and supporting documentation "
        "before resubmission.",
        styles["BodyText"],
    ),
    Spacer(1, 8),
    Paragraph("2. Missing Documentation", styles["Heading2"]),
    Paragraph(
        "Claims rejected for missing documentation should include the required supporting "
        "document before being resubmitted for review.",
        styles["BodyText"],
    ),
    Spacer(1, 8),
    Paragraph("3. Authorization Issues", styles["Heading2"]),
    Paragraph(
        "Claims requiring prior authorization should be reviewed against the applicable "
        "authorization record before resubmission.",
        styles["BodyText"],
    ),
    Spacer(1, 8),
    Paragraph("4. Duplicate Claims", styles["Heading2"]),
    Paragraph(
        "Potential duplicate claims should be reviewed before resubmission to avoid repeated "
        "processing of the same service.",
        styles["BodyText"],
    ),
]
doc.build(story)
print(f"Created {out}")
