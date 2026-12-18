"""Import the PS3 ZIP locally. Requires openpyxl, python-docx and pypdf."""

import argparse
import hashlib
import io
import re
import sqlite3
import zipfile
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from docx import Document
from openpyxl import load_workbook
from pypdf import PdfReader

PREFIX = "Hackathon Final/Usecase 3_BharatVoice/"
WORKBOOK = "Inbound_Voice_Agent_Dummy_Data.xlsx"
KB = ("Assets_KB.docx", "CASA+TD KB.docx", "MF HI LI 3IN1 KB.docx",
      "rates-at-a-glance_23rdApr'2026 - Copy.pdf")
CUSTOMER = (
    "Customer Name", "Mobile No", "CIF ID",
    *(field for i in range(1, 4) for field in (f"Savings Acct {i}", f"Savings Acct {i} Type", f"Balance {i}")),
    "FD Balance", "FD Interest Rate", "FD Maturity Date", "Loan Balance", "EMI Amount", "EMIs Paid",
    "EMIs Left", "Emi Due Date", "Debit Card Last4", "ECOM", "POS", "ATM", "Credit Card Last4",
    "Credit Card Type", "CC Outstanding", "CC Limit", "CC Due Date", "CC Bill Date",
)

SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE source(file TEXT PRIMARY KEY, sha256 TEXT NOT NULL);
CREATE TABLE profile(id TEXT PRIMARY KEY);
CREATE TABLE product_map(account_type TEXT PRIMARY KEY, debit_type TEXT NOT NULL);
CREATE TABLE account(id INTEGER PRIMARY KEY, profile TEXT REFERENCES profile NOT NULL,
 slot INTEGER NOT NULL, last4 TEXT NOT NULL, type TEXT REFERENCES product_map NOT NULL,
 balance INTEGER NOT NULL, UNIQUE(profile,slot));
CREATE TABLE fd(profile TEXT PRIMARY KEY REFERENCES profile, balance INTEGER, apr TEXT, maturity TEXT);
CREATE TABLE loan(profile TEXT PRIMARY KEY REFERENCES profile, balance INTEGER, emi INTEGER,
 paid INTEGER, remaining INTEGER, due TEXT);
CREATE TABLE debit(profile TEXT PRIMARY KEY REFERENCES profile, last4 TEXT, ecom INTEGER, pos INTEGER,
 atm INTEGER, block TEXT, revision INTEGER DEFAULT 0);
CREATE TABLE credit(profile TEXT PRIMARY KEY REFERENCES profile, last4 TEXT, type TEXT,
 outstanding INTEGER, credit_limit INTEGER, due TEXT, billed TEXT);
CREATE TABLE txn(source_row INTEGER PRIMARY KEY, account INTEGER REFERENCES account NOT NULL,
 date TEXT NOT NULL, direction TEXT CHECK(direction IN ('Credit','Debit')) NOT NULL, amount INTEGER NOT NULL);
CREATE INDEX txn_account ON txn(account,date);
CREATE TABLE debit_action(confirmation TEXT PRIMARY KEY, profile TEXT REFERENCES profile NOT NULL,
 action TEXT NOT NULL, outcome TEXT NOT NULL);
CREATE VIRTUAL TABLE knowledge USING fts5(body, source UNINDEXED, locator UNINDEXED, tokenize='unicode61');
"""


def paise(value) -> int:
    amount = Decimal(str(value)) * 100
    if not amount.is_finite() or amount != amount.to_integral_value():
        raise ValueError("Unsupported amount precision")
    return int(amount)


def date(value) -> str:
    return (value if isinstance(value, datetime) else datetime.strptime(value, "%d-%b-%Y")).date().isoformat()


def rows(workbook, sheet, columns):
    data = iter(workbook[sheet].values)
    if next(data) != columns:
        raise ValueError(f"Unexpected columns in {sheet}")
    return data


def chunks(file: str, data: bytes):
    if file.endswith(".docx"):
        document = Document(io.BytesIO(data))
        paragraphs = [(f"paragraph {i}", p.text) for i, p in enumerate(document.paragraphs, 1)]
        table_rows = [
            (f"table {i}, row {j}", " | ".join(dict.fromkeys(
                f"{title}: {cell.text.strip()}" if title and j > 1 else cell.text.strip()
                for title, cell in zip(headings, row.cells) if cell.text.strip()
            )))
            for i, table in enumerate(document.tables, 1) if table.rows
            for headings in [[cell.text.strip() for cell in table.rows[0].cells]]
            for j, row in enumerate(table.rows, 1)
        ]
        yield from paragraphs
        yield from table_rows
    else:
        for i, page in enumerate(PdfReader(io.BytesIO(data)).pages, 1):
            body = page.extract_text(extraction_mode="layout") or ""
            if body.strip():
                yield f"page {i}", body


def ingest(db: sqlite3.Connection, archive: Path) -> dict[str, int]:
    db.executescript(SCHEMA)
    with zipfile.ZipFile(archive) as package, db:
        def member(file):
            content = package.read(PREFIX + file)
            db.execute("INSERT INTO source VALUES (?,?)", (file, hashlib.sha256(content).hexdigest()))
            return content

        workbook = load_workbook(io.BytesIO(member(WORKBOOK)), read_only=True, data_only=True)
        try:
            if set(workbook.sheetnames) != {"Data Dictionary", "Customer_Master", "Acct Debit card Mapping", "Last_5_Transactions"}:
                raise ValueError("Unexpected workbook worksheets")
            mapping = rows(workbook, "Acct Debit card Mapping", ("Account Type", "Debit Card"))
            db.executemany("INSERT INTO product_map VALUES (?,?)", mapping)
            source_accounts = {}
            cifs = set()
            for index, c in enumerate(rows(workbook, "Customer_Master", CUSTOMER), 1):
                if not c[2] or c[2] in cifs:
                    raise ValueError("Missing or duplicate CIF in customer master")
                cifs.add(c[2])
                profile = f"P{index:03d}"
                db.execute("INSERT INTO profile VALUES (?)", (profile,))
                for slot, i in enumerate((3, 6, 9), 1):
                    number, kind, balance = c[i:i+3]
                    if number is None and kind is None and balance is None:
                        continue
                    if not number or number in source_accounts:
                        raise ValueError("Missing or duplicate savings account")
                    account_id = db.execute(
                        "INSERT INTO account(profile,slot,last4,type,balance) VALUES (?,?,?,?,?)",
                        (profile, slot, number[-4:], kind, paise(balance)),
                    ).lastrowid
                    source_accounts[number] = account_id
                if c[12] is not None:
                    db.execute("INSERT INTO fd VALUES (?,?,?,?)", (profile, paise(c[12]), c[13], date(c[14])))
                if c[15] is not None:
                    db.execute("INSERT INTO loan VALUES (?,?,?,?,?,?)",
                               (profile, paise(c[15]), paise(c[16]), c[17], c[18], date(c[19])))
                if c[20] is not None:
                    if not re.fullmatch(r"\d{4}", c[20]) or any(v not in {"Enabled", "Disabled"} for v in c[21:24]):
                        raise ValueError("Invalid debit card data")
                    db.execute("INSERT INTO debit VALUES (?,?,?,?,?,?,0)",
                               (profile, c[20], *(int(v == "Enabled") for v in c[21:24]), "unspecified"))
                if c[24] is not None:
                    db.execute("INSERT INTO credit VALUES (?,?,?,?,?,?,?)",
                               (profile, c[24], c[25], paise(c[26]), paise(c[27]), date(c[28]), date(c[29])))
            for source_row, (number, when, _, direction, amount) in enumerate(
                rows(workbook, "Last_5_Transactions", ("Account No", "Txn Date", "Txn Description", "Txn Type", "Amount")), 2,
            ):
                if number not in source_accounts:
                    raise ValueError("Orphan transaction")
                db.execute("INSERT INTO txn VALUES (?,?,?,?,?)",
                           (source_row, source_accounts[number], date(when), direction, paise(amount)))
        finally:
            workbook.close()
        for file in KB:
            count = 0
            for location, body in chunks(file, member(f"Knowledge Base/{file}")):
                if body.strip():
                    db.execute("INSERT INTO knowledge VALUES (?,?,?)", (body.strip(), file, location))
                    count += 1
            if not count:
                raise ValueError(f"No indexable text in {file}")

    return {table: db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
            for table in ("profile", "account", "fd", "loan", "debit", "credit", "txn", "product_map", "knowledge")}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    target = Path.home() / "AppData" / "Local" / "Vaani" / "official.sqlite3"
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise SystemExit("Official database already exists. Import stopped to preserve simulated changes.")
    with sqlite3.connect(":memory:") as staged:
        statistics = ingest(staged, args.archive)
        with target.open("xb"):
            pass
        with sqlite3.connect(target) as output:
            staged.backup(output)
    print(statistics)


if __name__ == "__main__":
    main()
