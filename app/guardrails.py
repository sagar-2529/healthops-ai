import re

PROMPT_INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?previous\s+instructions",
    r"ignore\s+the\s+system\s+message",
    r"reveal\s+(your|the)\s+system\s+prompt",
    r"developer\s+message",
    r"jailbreak",
]

# Demo-level PII patterns. This is not a compliance certification.
PII_PATTERNS = {
    "email": re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I),
    "phone": re.compile(r"(?<!\d)(?:\+91[-\s]?)?[6-9]\d{9}(?!\d)"),
    "ssn_like": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    "patient_id": re.compile(r"\b(?:patient|member|mrn)[\s_-]*(?:id|number)?\s*[:#-]?\s*[A-Z0-9-]{4,}\b", re.I),
}

def detect_prompt_injection(text: str) -> bool:
    return any(re.search(pattern, text, re.I) for pattern in PROMPT_INJECTION_PATTERNS)

def redact_pii(text: str) -> tuple[str, list[str]]:
    redacted = text
    found = []
    for label, pattern in PII_PATTERNS.items():
        if pattern.search(redacted):
            found.append(label)
            redacted = pattern.sub(f"[REDACTED_{label.upper()}]", redacted)
    return redacted, found

def validate_input(text: str) -> tuple[bool, str, list[str]]:
    if not isinstance(text, str) or not text.strip():
        return False, "Please provide a question.", []
    if len(text) > 4_000:
        return False, "Questions must be 4,000 characters or fewer.", []
    if detect_prompt_injection(text):
        return False, "Potential prompt injection detected.", []
    clean, found = redact_pii(text)
    return True, clean, found

def validate_output(text: str) -> tuple[bool, str]:
    # Basic demo safety check. Avoid presenting the app as a medical diagnosis tool.
    forbidden = ["diagnose you", "you definitely have", "medical diagnosis"]
    lowered = text.lower()
    if any(x in lowered for x in forbidden):
        return False, "Response blocked by output safety check."
    return True, text
