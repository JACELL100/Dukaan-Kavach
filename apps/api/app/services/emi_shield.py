"""EMI shield (plan 7.9): on a payout day, today's loan EMI is paid from the payout ("EMI first" consent).
Loans and EMIs are SIMULATED."""
from __future__ import annotations

from datetime import date

from ..db import get_db


def emi_due(merchant_id: str) -> dict | None:
    return get_db().one("select * from loans where merchant_id = :m and status = 'active' order by created_at desc "
                        "limit 1", {"m": merchant_id})


def cover(loan: dict, d: date, amount_paise: int) -> None:
    db = get_db()
    db.insert("emi_ledger", {"loan_id": loan["id"], "merchant_id": loan["merchant_id"], "date": d.isoformat(),
                             "amount_paise": amount_paise, "status": "covered_by_kavach"},
              on_conflict="loan_id, date", update=["status", "amount_paise"], returning=False)
    db.execute("update loans set outstanding_paise = case when outstanding_paise > :a then outstanding_paise - :a "
               "else 0 end where id = :id", {"a": amount_paise, "id": loan["id"]})
