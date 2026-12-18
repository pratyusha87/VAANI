import re
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from . import bank_narration as say
from .banking import BankingReply, BankingUnavailable, Capability, DebitAction

CHANNELS = {
    DebitAction.ENABLE_ECOM: ("ecom", 1), DebitAction.DISABLE_ECOM: ("ecom", 0),
    DebitAction.ENABLE_POS: ("pos", 1), DebitAction.DISABLE_POS: ("pos", 0),
    DebitAction.ENABLE_ATM: ("atm", 1), DebitAction.DISABLE_ATM: ("atm", 0),
}


def money(paise: int) -> str:
    sign = "-" if paise < 0 else ""
    rupees, cents = divmod(abs(paise), 100)
    return f"{sign}INR {rupees:,}.{cents:02d}"


class OfficialBank:
    approval_requires_profile = True
    private_data = True

    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def connect(self, *, write=False):
        uri = self.path.resolve().as_uri() + ("?mode=rw" if write else "?mode=ro")
        with closing(sqlite3.connect(uri, uri=True)) as conn, conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys=ON")
            if write:
                conn.execute("BEGIN IMMEDIATE")
            yield conn

    def has_profile(self, principal: str) -> bool:
        with self.connect() as db:
            return db.execute("SELECT 1 FROM profile WHERE id=?", (principal,)).fetchone() is not None

    def read(self, principal: str, capability: Capability) -> str:
        return self.read_result(principal, capability).display

    def read_result(self, principal: str, capability: Capability, language: str | None = None) -> BankingReply:
        english = language == "en"
        with self.connect() as db:
            if not db.execute("SELECT 1 FROM profile WHERE id=?", (principal,)).fetchone():
                raise BankingUnavailable
            accounts = db.execute("SELECT * FROM account WHERE profile=? ORDER BY slot", (principal,)).fetchall()
            fd = db.execute("SELECT * FROM fd WHERE profile=?", (principal,)).fetchone()
            loan = db.execute("SELECT * FROM loan WHERE profile=?", (principal,)).fetchone()
            debit = db.execute("SELECT * FROM debit WHERE profile=?", (principal,)).fetchone()
            credit = db.execute("SELECT * FROM credit WHERE profile=?", (principal,)).fetchone()
            if capability == Capability.SAVINGS:
                display = "\n".join(f"{a['type']} account ending {a['last4']}: {money(a['balance'])}" for a in accounts)
                narration = None
                if language:
                    try:
                        lines = []
                        for account in accounts:
                            last = say.digits(account["last4"], english)
                            balance = say.amount(account["balance"], english)
                            if english:
                                lines.append(f"Your account ends in {last}. Your balance is {balance}.")
                            elif language == "hinglish":
                                lines.append(f"आपके अकाउंट के आखिरी अंक हैं, {last}। आपका बैलेंस है, {balance}।")
                            else:
                                lines.append(f"आपके खाते के आखिरी अंक हैं, {last}। आपके खाते में {balance} हैं।")
                        narration = " ".join(lines)
                    except ValueError:
                        pass
                return BankingReply(display, narration)
            if capability == Capability.FIXED_DEPOSITS:
                if not fd:
                    return BankingReply("No fixed deposit is recorded.")
                display = f"Fixed deposits {money(fd['balance'])}, rate {fd['apr']}, maturity {fd['maturity']}."
                narration = None
                if language:
                    try:
                        value = say.amount(fd['balance'], english)
                        rate = say.rate(fd['apr'], english)
                        maturity = say.date_words(fd['maturity'], english)
                        if english:
                            narration = f"Your fixed deposit is {value}. The interest rate is {rate}. It matures on {maturity}."
                        elif language == "hinglish":
                            narration = f"आपकी एफ डी {value} की है। इंटरेस्ट रेट है, {rate}। मैच्योरिटी डेट है, {maturity}।"
                        else:
                            narration = f"आपकी सावधि जमा {value} की है। ब्याज की दर है, {rate}। इसकी अवधि {maturity} को पूरी होगी।"
                    except ValueError:
                        pass
                return BankingReply(display, narration)
            if capability == Capability.LOANS:
                return BankingReply((f"Loan balance {money(loan['balance'])}. EMI {money(loan['emi'])}, "
                        f"{loan['paid']} paid, {loan['remaining']} remaining, next due {loan['due']}.") if loan else "No loan is recorded.")
            if capability == Capability.CREDIT_CARDS:
                return BankingReply((f"Credit card ending {credit['last4']}, type {credit['type'] or 'unavailable'}. "
                        f"Outstanding {money(credit['outstanding'])}, limit {money(credit['credit_limit'])}. "
                        f"Billed {credit['billed']}, due {credit['due']}.") if credit else "No credit card is recorded.")
            if capability == Capability.DEBIT_CARDS:
                if not debit:
                    return BankingReply("No debit card is recorded.")
                try:
                    narration = say.debit_settings(
                        debit["last4"], debit["block"], debit["ecom"], debit["pos"], debit["atm"], english,
                    )
                except ValueError:
                    raise BankingUnavailable from None
                channels = ", ".join(f"{name.upper()} {'enabled' if debit[name] else 'disabled'}" for name in ("ecom", "pos", "atm"))
                return BankingReply(f"Debit card ending {debit['last4']}. {channels}. Simulated block status: {debit['block']}.",
                                    narration if language else None)
            if capability == Capability.TRANSACTIONS:
                transactions = db.execute(
                    "SELECT a.last4, t.date, t.direction, t.amount FROM txn t JOIN account a ON a.id=t.account "
                    "WHERE a.profile=? ORDER BY t.date DESC, t.source_row DESC LIMIT 5", (principal,),
                ).fetchall()
                display = "\n".join(f"{t['date']} account ending {t['last4']}: {t['direction']} {money(t['amount'])}"
                                    for t in transactions) or "No transaction is recorded."
                narration = None
                if language:
                    try:
                        lines = []
                        for t in transactions[:1]:
                            credit = {"credit": True, "debit": False}[t["direction"].casefold()]
                            when = say.date_words(t['date'], english)
                            last = say.digits(t['last4'], english)
                            value = say.amount(t['amount'], english)
                            if english:
                                flow = "came in" if credit else "went out"
                                lines.append(f"Your account ends in {last}. On {when}, {value} {flow}.")
                            elif language == "hinglish":
                                flow = "क्रेडिट हुए" if credit else "डेबिट हुए"
                                lines.append(f"आपके अकाउंट के आखिरी अंक हैं, {last}। {when} को {value} {flow}।")
                            else:
                                flow = "जमा हुए" if credit else "कटे"
                                lines.append(f"आपके खाते के आखिरी अंक हैं, {last}। {when} को {value} {flow}।")
                        if len(transactions) > 1:
                            lines.append("The remaining transactions are on screen." if english else "बाकी लेनदेन स्क्रीन पर हैं।")
                        narration = " ".join(lines)
                    except (ValueError, KeyError):
                        pass
                return BankingReply(display, narration)
            return BankingReply(f"Savings accounts: {len(accounts)}. Total savings: {money(sum(a['balance'] for a in accounts))}. "
                    f"Fixed deposit: {'recorded' if fd else 'none recorded'}. Loan: {'recorded' if loan else 'none recorded'}. "
                    f"Debit card: {'recorded' if debit else 'none recorded'}. Credit card: {'recorded' if credit else 'none recorded'}.")

    def approved_answer(self, question: str) -> str | None:
        result = self.knowledge_result(question)
        return result.display if result else None

    def knowledge_result(self, question: str) -> BankingReply | None:
        stop = {"a", "i", "the", "is", "of", "it", "and", "for", "what", "are", "please", "me", "about", "tell", "my"}
        terms = list(dict.fromkeys(
            word for word in re.findall(r"[a-z0-9]+", question.lower()) if len(word) > 1 and word not in stop
        ))[:8]
        if not terms:
            return None
        match = " AND ".join(f'"{word}"' for word in terms)
        with self.connect() as db:
            row = db.execute(
                "SELECT body, source, locator FROM knowledge WHERE knowledge MATCH ? "
                "ORDER BY rank, rowid LIMIT 1", (match,),
            ).fetchone()
        if not row:
            return None
        # Keep PDF rows and table context together. Use the source locator for the full excerpt.
        body = row["body"]
        if len(body) > 1400:
            return BankingReply(f"A matching section is available in {row['source']}, {row['locator']}. Consult the full source for its conditions.")
        display = f"{body}\nSource: {row['source']}, {row['locator']}."
        # Read the complete source passage only when it is short running prose.
        # Tables, links and identifier-like digit sequences stay on screen.
        narration = None
        if (len(body) <= 750 and "\n" not in body and not re.search(
            r"\||https?://|\[\[|\d(?:[ -]?\d){5,}", body, re.IGNORECASE
        )):
            narration = body.strip()
        return BankingReply(display, narration)

    def _card(self, db, principal, reference):
        row = db.execute("SELECT * FROM debit WHERE profile=?", (principal,)).fetchone()
        if row is None or reference not in {"default", row["last4"]}:
            raise BankingUnavailable
        return row

    def _check_action(self, card, action):
        if card["block"] == "permanent" or (action in CHANNELS and card["block"] == "temporary"):
            raise BankingUnavailable

    def preview_debit(self, principal: str, card_reference: str, action: DebitAction) -> str:
        return self.preview_at_revision(principal, card_reference, action)[0]

    def preview_at_revision(self, principal: str, card_reference: str, action: DebitAction):
        preview, revision, _ = self.preview_with_ending(principal, card_reference, action)
        return preview, revision

    def preview_with_ending(self, principal: str, card_reference: str, action: DebitAction):
        with self.connect() as db:
            card = self._card(db, principal, card_reference)
            self._check_action(card, action)
            return f"Simulate {action.value.replace('_', ' ')} on debit card ending {card['last4']}.", card["revision"], card["last4"]

    def commit_debit(self, principal, card_reference, action, confirmation_id) -> str:
        return self.commit_at_revision(principal, card_reference, action, confirmation_id)

    def commit_at_revision(self, principal, card_reference, action, confirmation_id, *, expected_revision=None) -> str:
        with self.connect(write=True) as db:
            previous = db.execute("SELECT * FROM debit_action WHERE confirmation=?", (confirmation_id,)).fetchone()
            if previous:
                if (previous["profile"], previous["action"]) != (principal, action.value):
                    raise BankingUnavailable
                return previous["outcome"]
            card = self._card(db, principal, card_reference)
            if expected_revision is not None and card["revision"] != expected_revision:
                raise BankingUnavailable
            self._check_action(card, action)
            if action in CHANNELS:
                column, target = CHANNELS[action]
            else:
                column = "block"
                target = "permanent" if action == DebitAction.PERMANENT_BLOCK else "temporary"
            db.execute(f"UPDATE debit SET {column}=?, revision=revision+1 WHERE profile=?", (target, principal))
            if self._card(db, principal, card_reference)[column] != target:
                raise BankingUnavailable
            outcome = f"Simulated action verified: {action.value.replace('_', ' ')} on card ending {card['last4']}."
            db.execute("INSERT INTO debit_action VALUES (?,?,?,?)", (confirmation_id, principal, action.value, outcome))
            db.execute(
                "CREATE TABLE IF NOT EXISTS debit_action_timestamp ("
                "confirmation TEXT PRIMARY KEY REFERENCES debit_action, applied_at TEXT NOT NULL)"
            )
            db.execute("INSERT INTO debit_action_timestamp VALUES (?, strftime('%Y-%m-%dT%H:%M:%fZ','now'))",
                       (confirmation_id,))
            return outcome
