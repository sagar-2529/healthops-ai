from pathlib import Path
import random
import sqlite3
from datetime import date, timedelta

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
DB = DATA / "healthops.db"

random.seed(42)

conn = sqlite3.connect(DB)
cur = conn.cursor()

cur.executescript("""
DROP TABLE IF EXISTS claims;
DROP TABLE IF EXISTS providers;

CREATE TABLE providers (
    provider_id TEXT PRIMARY KEY,
    provider_name TEXT NOT NULL,
    specialization TEXT NOT NULL,
    city TEXT NOT NULL
);

CREATE TABLE claims (
    claim_id TEXT PRIMARY KEY,
    provider_id TEXT NOT NULL,
    claim_date TEXT NOT NULL,
    amount REAL NOT NULL,
    status TEXT NOT NULL,
    rejection_reason TEXT,
    FOREIGN KEY(provider_id) REFERENCES providers(provider_id)
);
""")

specializations = ["Cardiology", "Orthopedics", "Dermatology", "General Medicine", "Pediatrics"]
cities = ["Delhi", "Mumbai", "Bengaluru", "Hyderabad", "Chennai"]

providers = []
for i in range(1, 21):
    providers.append(
        (
            f"P{i:04d}",
            f"Provider {i:02d}",
            random.choice(specializations),
            random.choice(cities),
        )
    )

cur.executemany("INSERT INTO providers VALUES (?, ?, ?, ?)", providers)

reasons = ["Missing document", "Invalid code", "Duplicate claim", "Eligibility issue", "Authorization issue"]

start = date(2026, 1, 1)
rows = []
for i in range(1, 10001):
    d = start + timedelta(days=random.randint(0, 242))
    status = random.choices(["Approved", "Rejected"], weights=[0.82, 0.18])[0]
    reason = random.choice(reasons) if status == "Rejected" else None
    rows.append(
        (
            f"C{i:06d}",
            random.choice(providers)[0],
            d.isoformat(),
            round(random.uniform(100, 50000), 2),
            status,
            reason,
        )
    )

cur.executemany("INSERT INTO claims VALUES (?, ?, ?, ?, ?, ?)", rows)
conn.commit()
conn.close()

print(f"Created {DB} with {len(providers)} providers and {len(rows)} claims.")
