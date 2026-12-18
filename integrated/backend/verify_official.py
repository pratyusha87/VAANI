"""Verify the private database against workbook records without printing record values."""

import argparse
import hashlib
import io
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from fastapi import HTTPException
from openpyxl import load_workbook

from .app.banking import BankingUnavailable, Capability, DebitAction
from .app.conversation import ConversationEngine
from .app.official import OfficialBank, money
from .import_official import CUSTOMER, PREFIX, WORKBOOK, date, paise, rows


def verify(archive: Path) -> None:
    path = Path.home() / "AppData" / "Local" / "Vaani" / "official.sqlite3"
    bank = OfficialBank(path)
    cases = []
    accounts = {}
    with ZipFile(archive) as source, bank.connect() as db:
        for row in db.execute("SELECT file, sha256 FROM source"):
            assert hashlib.sha256(source.read(PREFIX + row["file"])).hexdigest() == row["sha256"]
        workbook = load_workbook(io.BytesIO(source.read(PREFIX + WORKBOOK)), read_only=True, data_only=True)
        try:
            for i, customer in enumerate(rows(workbook, "Customer_Master", CUSTOMER), 1):
                profile = f"P{i:03d}"
                imported = db.execute(
                    "SELECT * FROM account WHERE profile=? ORDER BY slot", (profile,),
                ).fetchall()
                raw_accounts = [customer[j:j+3] for j in (3, 6, 9) if customer[j] is not None]
                assert len(raw_accounts) == len(imported)
                for (number, kind, balance), account in zip(raw_accounts, imported, strict=True):
                    assert (account["last4"], account["type"], account["balance"]) == (number[-4:], kind, paise(balance))
                    accounts[number] = (account["id"], profile)
                cases.append((profile, customer))
                expected = (
                    ("fd", (paise(customer[12]), customer[13], date(customer[14])) if customer[12] is not None else None),
                    ("loan", (paise(customer[15]), paise(customer[16]), customer[17], customer[18], date(customer[19])) if customer[15] is not None else None),
                    ("debit", (customer[20], *(int(v == "Enabled") for v in customer[21:24])) if customer[20] else None),
                    ("credit", (customer[24], customer[25], paise(customer[26]), paise(customer[27]), date(customer[28]), date(customer[29])) if customer[24] else None),
                )
                for table, values in expected:
                    record = db.execute(f"SELECT * FROM {table} WHERE profile=?", (profile,)).fetchone()
                    assert (tuple(record)[1:1+len(values)] if record is not None and values is not None else None) == values, table
                    assert (record is None) == (values is None), table

            source_txns = list(rows(workbook, "Last_5_Transactions", ("Account No", "Txn Date", "Txn Description", "Txn Type", "Amount")))
            stored = db.execute("SELECT * FROM txn ORDER BY source_row").fetchall()
            assert len(source_txns) == len(stored)
            raw_by_profile = {}
            for row_number, ((account_no, when, _, direction, amount), record) in enumerate(zip(source_txns, stored, strict=True), 2):
                account_id, profile = accounts[account_no]
                expected = (row_number, account_id, date(when), direction, paise(amount))
                assert tuple(record) == expected
                raw_by_profile.setdefault(profile, []).append((date(when), row_number, account_no[-4:], direction, paise(amount)))
            assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert not db.execute("PRAGMA foreign_key_check").fetchall()
            assert [tuple(r) for r in db.execute("SELECT * FROM product_map ORDER BY account_type")] == sorted(
                rows(workbook, "Acct Debit card Mapping", ("Account Type", "Debit Card"))
            )
        finally:
            workbook.close()

    checked = 0
    spoken_settings = 0
    for profile, customer in cases:
        amounts = {
            Capability.SAVINGS: [paise(customer[j]) for j in (5, 8, 11) if customer[j] is not None],
            Capability.FIXED_DEPOSITS: [paise(customer[12])] if customer[12] is not None else [],
            Capability.LOANS: [paise(customer[j]) for j in (15, 16) if customer[j] is not None],
            Capability.CREDIT_CARDS: [paise(customer[j]) for j in (26, 27) if customer[j] is not None],
        }
        for capability in Capability:
            answer = bank.read(profile, capability)
            assert answer
            assert all(money(amount) in answer for amount in amounts.get(capability, []))
            if capability == Capability.TRANSACTIONS:
                expected = [f"{when} account ending {suffix}: {direction} {money(amount)}"
                            for when, _, suffix, direction, amount in sorted(raw_by_profile[profile], reverse=True)[:5]]
                assert answer.splitlines() == expected
            if capability == Capability.DEBIT_CARDS and customer[20]:
                assert customer[20] in answer
                for language in ("en", "hi", "hinglish"):
                    reply = bank.read_result(profile, capability, language)
                    assert reply.display == answer and reply.narration
                    english = language == "en"
                    labels = ("Online payments", "P O S", "A T M") if english else ("ऑनलाइन भुगतान", "पी ओ एस", "ए टी एम")
                    words = ("disabled", "enabled") if english else ("बंद", "चालू")
                    for label, setting in zip(labels, customer[21:24], strict=True):
                        assert setting in ("Enabled", "Disabled")
                        assert f"{label} {words[setting == 'Enabled']}" in reply.narration
                    spoken_settings += 1
            if capability == Capability.RELATIONSHIP:
                assert money(sum(amounts[Capability.SAVINGS])) in answer
            checked += 1
    print(f"{len(cases)} customer records, {len(accounts)} account links, {len(source_txns)} transactions, {checked} workflow replies reconciled.")
    print(f"{spoken_settings} debit settings narration templates checked against workbook switches.")
    assert bank.approved_answer("fixed deposit")
    assert bank.approved_answer("qzxtjbunknown") is None
    from .app.voice import speech_payload

    official_excerpt = bank.approved_answer("fixed deposit")
    for language in ("en", "hi", "hinglish"):
        assert official_excerpt not in speech_payload(official_excerpt, local_display_only=True, language=language)
    print("Imported source SHA-256 checks passed. Official knowledge excerpts stay out of the speech payload.")


def verify_controls():
    path = Path.home() / "AppData" / "Local" / "Vaani" / "official.sqlite3"
    with TemporaryDirectory(prefix="vaani-official-check-") as temp:
        scratch = Path(temp) / "private-validation.sqlite3"
        with OfficialBank(path).connect() as source, closing(sqlite3.connect(scratch)) as target:
            source.backup(target)
        with OfficialBank(scratch).connect() as db:
            customer = db.execute("SELECT profile FROM debit WHERE block='unspecified' ORDER BY profile LIMIT 1").fetchone()[0]
        bank = OfficialBank(scratch)
        engine = ConversationEngine(bank, "VALIDATION_ONLY-local-secret")
        token, call = engine.start("en")
        _, second = engine.start("en")
        try:
            engine.read(call, Capability.SAVINGS)
        except HTTPException as error:
            assert error.status_code == 403
        else:
            raise AssertionError("Unauthenticated read succeeded")
        challenge = engine.begin_approval(call)
        engine.approve(challenge, "VALIDATION_ONLY-local-secret", customer)
        preview = engine.prepare_debit(call, "default", DebitAction.TEMPORARY_BLOCK)
        try:
            engine.confirm_debit(second, preview["confirmation_id"])
        except HTTPException as error:
            assert error.status_code == 403
        else:
            raise AssertionError("Cross-session action succeeded")
        first = engine.confirm_debit(call, preview["confirmation_id"])
        assert first == engine.confirm_debit(call, preview["confirmation_id"])
        assert "temporary" in bank.read(customer, Capability.DEBIT_CARDS)
        with bank.connect() as db:
            assert db.execute("SELECT count(*) FROM debit_action WHERE confirmation=?", (preview["confirmation_id"],)).fetchone()[0] == 1
            assert db.execute("SELECT applied_at FROM debit_action_timestamp WHERE confirmation=?",
                              (preview["confirmation_id"],)).fetchone()[0]
        try:
            bank.preview_debit(customer, "default", DebitAction.ENABLE_ECOM)
        except BankingUnavailable:
            pass
        else:
            raise AssertionError("Blocked card accepted a channel change")
        assert "temporary" in OfficialBank(scratch).read(customer, Capability.DEBIT_CARDS)
        with bank.connect() as db:
            other = db.execute("SELECT * FROM debit WHERE profile <> ? AND block='unspecified' ORDER BY profile LIMIT 1",
                               (customer,)).fetchone()
        toggle = DebitAction.DISABLE_ECOM if other["ecom"] else DebitAction.ENABLE_ECOM
        bank.commit_debit(other["profile"], "default", toggle, "VERIFY_ONLY-channel")
        with bank.connect() as db:
            current = db.execute("SELECT * FROM debit WHERE profile=?", (other["profile"],)).fetchone()
            assert (current["pos"], current["atm"], current["block"]) == (other["pos"], other["atm"], other["block"])
            assert current["ecom"] != other["ecom"]
        bank.commit_debit(other["profile"], "default", DebitAction.PERMANENT_BLOCK, "VERIFY_ONLY-permanent")
        for action in DebitAction:
            try:
                bank.preview_debit(other["profile"], "default", action)
            except BankingUnavailable:
                continue
            raise AssertionError("Permanent block accepted a new action")
        engine.end(token)
    print("Disposable copy passed authorisation, readback, duplicate prevention, permanent block, persistent temporary block and channel isolation.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    verify(parser.parse_args().archive)
    verify_controls()
