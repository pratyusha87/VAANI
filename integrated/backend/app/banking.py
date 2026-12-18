from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


class Capability(StrEnum):
    SAVINGS = "savings"
    FIXED_DEPOSITS = "fixed_deposits"
    LOANS = "loans"
    CREDIT_CARDS = "credit_cards"
    DEBIT_CARDS = "debit_cards"
    TRANSACTIONS = "transactions"
    RELATIONSHIP = "relationship"


class BankingUnavailable(Exception):
    pass


class DebitAction(StrEnum):
    TEMPORARY_BLOCK = "temporary_block"
    PERMANENT_BLOCK = "permanent_block"
    ENABLE_ECOM = "enable_ecom"
    DISABLE_ECOM = "disable_ecom"
    ENABLE_POS = "enable_pos"
    DISABLE_POS = "disable_pos"
    ENABLE_ATM = "enable_atm"
    DISABLE_ATM = "disable_atm"


class BankingService(Protocol):
    def read(self, principal: str, capability: Capability) -> str: ...

    def approved_answer(self, question: str) -> str | None: ...

    def preview_debit(self, principal: str, card_reference: str, action: DebitAction) -> str: ...

    def commit_debit(
        self, principal: str, card_reference: str, action: DebitAction, confirmation_id: str,
    ) -> str: ...


class MissingBankingInputs:
    def read(self, principal: str, capability: Capability) -> str:
        raise BankingUnavailable

    def approved_answer(self, question: str) -> str | None:
        return None

    def preview_debit(self, principal: str, card_reference: str, action: DebitAction) -> str:
        raise BankingUnavailable

    def commit_debit(
        self, principal: str, card_reference: str, action: DebitAction, confirmation_id: str,
    ) -> str:
        raise BankingUnavailable


@dataclass(frozen=True)
class BankingReply:
    display: str
    narration: str | None = None
