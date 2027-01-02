#!/usr/bin/env python3
"""Normalize Shinhan semicolon-delimited transaction exports for the public ledger."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
from pathlib import Path

UNIT_RE = re.compile(r"(?<!\d)(101|102|201|202|301|302|401|402|501)\s*호?")
ALIASES = {
    "김정완": "102",
    "정동헌": "401",
    "오순진": "401",
    "박문자": "201",
    "임기성": "501",
    "박현수": "302",
    "박옥자": "101",
    "김용인": "402",
    "박성재": "301",
    "정용복": "202",
}
NUMERIC_ID_RE = re.compile(r"(?<!\d)\d{10,}(?!\d)")


def amount(value: str | None) -> int:
    value = (value or "").strip().replace(",", "")
    return int(value) if value else 0


def load_rows(path: Path) -> list[dict[str, str]]:
    raw = path.read_bytes()
    decoded = None
    for encoding in ("utf-8-sig", "cp949"):
        try:
            decoded = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if decoded is None:
        raise ValueError("지원하는 문자 인코딩(UTF-8/CP949)이 아닙니다.")
    sample = decoded[:4096]
    delimiter = ";" if sample.count(";") >= sample.count(",") else ","
    rows = list(csv.DictReader(io.StringIO(decoded), delimiter=delimiter))
    required = {"거래일자", "거래시간", "적요", "출금(원)", "입금(원)", "내용", "잔액(원)"}
    if not rows or not required.issubset(rows[0]):
        raise ValueError("신한은행 거래내역 열 구성을 확인할 수 없습니다.")
    return [row for row in rows if (row.get("거래일자") or "").strip()]


def normalize(rows: list[dict[str, str]]) -> list[dict]:
    result = []
    for row in rows:
        date = (row.get("거래일자") or "").strip()
        time = (row.get("거래시간") or "").strip()
        debit, credit = amount(row.get("출금(원)")), amount(row.get("입금(원)"))
        if not date or debit == credit == 0:
            continue
        direction = "in" if credit else "out"
        value = credit or debit
        memo = (row.get("적요") or "").strip()
        counterparty = (row.get("내용") or "").strip()
        redacted = bool(NUMERIC_ID_RE.search(counterparty))
        if redacted:
            counterparty = NUMERIC_ID_RE.sub("[식별번호 생략]", counterparty)
        joined = f"{memo} {counterparty}"
        match = UNIT_RE.search(joined)
        unit = match.group(1) if match else None
        if direction == "in" and unit is None:
            normalized_joined = re.sub(r"\s+", "", joined)
            for name, mapped_unit in ALIASES.items():
                if name in normalized_joined:
                    unit = mapped_unit
                    break
        fee_month = None
        status = None if direction == "out" else "review"
        note = None
        if direction == "in":
            if unit and value == 50000 and not redacted:
                fee_month = date[:7]
                status = None
            if unit == "102" and date == "2026-10-01":
                fee_month, status = None, "review"
                note = "기존 현황에서 9월/10월 대상 월 확인이 남아 있음"
            if value != 50000:
                fee_month, status = None, "review"
                note = "선납·보충 납부 가능성이 있어 대상 월 배분 확인 필요"
            if redacted:
                fee_month, status = None, "review"
                note = "원본 식별번호는 제외; 거래 귀속 확인 필요"
        key = "|".join((date, time, direction, str(value), memo, counterparty))
        ident = hashlib.sha256(key.encode("utf-8")).hexdigest()[:20]
        item = {
            "id": ident,
            "date": date,
            "time": time,
            "direction": direction,
            "amount": value,
            "memo": memo,
            "counterparty": counterparty,
            "unit": unit,
            "feeMonth": fee_month,
            "balance": amount(row.get("잔액(원)")),
        }
        if status:
            item["status"] = status
        if note:
            item["note"] = note
        result.append(item)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="신한 거래내역 CSV/TXT")
    parser.add_argument("--merge", type=Path, help="기존 ledger.json과 병합")
    parser.add_argument("--output", type=Path, default=Path("data/ledger.json"))
    args = parser.parse_args()

    imported = normalize(load_rows(args.input))
    allocations_path = Path(__file__).resolve().parents[1] / "data" / "allocations.json"
    if allocations_path.exists():
        allocations = json.loads(allocations_path.read_text(encoding="utf-8"))
        for item in imported:
            override = allocations.get(item["id"])
            if override:
                item.update({key: value for key, value in override.items() if key != "status"})
                if override.get("status") == "confirmed":
                    item.pop("status", None)
    existing = json.loads(args.merge.read_text(encoding="utf-8")) if args.merge and args.merge.exists() else {}
    by_id = {item["id"]: item for item in existing.get("transactions", [])}
    by_id.update({item["id"]: item for item in imported})
    transactions = sorted(by_id.values(), key=lambda item: (item["date"], item.get("time", "")), reverse=True)
    oldest = min(imported, key=lambda item: (item["date"], item.get("time", "")))
    signed = oldest["amount"] if oldest["direction"] == "in" else -oldest["amount"]
    opening = oldest["balance"] - signed
    for item in transactions:
        item.pop("balance", None)
    ledger = {
        "currency": "KRW",
        "openingBalance": existing.get("openingBalance", opening),
        "coverageNote": f"거래내역 {len(imported)}건 처리: {min(x['date'] for x in imported)} ~ {max(x['date'] for x in imported)}. 원본 파일은 저장소에 포함하지 않았습니다. 관리비 대상 월이 불분명한 입금은 확인 필요로 남겼습니다.",
        "transactions": transactions,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"처리 {len(imported)}건 / 원장 {len(transactions)}건 / 기초잔액 {ledger['openingBalance']:,}원")


if __name__ == "__main__":
    main()
