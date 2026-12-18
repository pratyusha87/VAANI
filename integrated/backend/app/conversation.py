import secrets
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from hmac import compare_digest

from fastapi import HTTPException

from .audit import AuditLog
from .bank_narration import debit_speech
from .banking import BankingReply, BankingService, BankingUnavailable, Capability, DebitAction

DEMO_PRINCIPAL = "local-demo-principal"


@dataclass
class PendingAction:
    confirmation_id: str
    card_reference: str
    action: DebitAction
    expires: float
    revision: int | None = None
    attempted: bool = False
    outcome: str | None = None
    ending: str | None = field(default=None, repr=False)


@dataclass(frozen=True)
class SpokenReply:
    id: str
    text: str = field(repr=False)
    revision: int
    expires: float
    language: str
    requires_approval: bool


@dataclass
class Call:
    interaction: str
    language: str
    expires: float
    challenge: str | None = None
    challenge_expires: float = 0
    authenticated_until: float = 0
    principal: str = DEMO_PRINCIPAL
    handoff: bool = False
    handoff_accepted: bool = False
    agent_updates: deque[str] = field(default_factory=lambda: deque(maxlen=12), repr=False)
    voice_connected: bool = False
    pending: PendingAction | None = None
    last_intent: str | None = None
    last_capability: Capability | None = None
    clarification_expires: float = 0
    turn_revision: int = 0
    speech: SpokenReply | None = field(default=None, repr=False)
    audit: deque = field(default_factory=lambda: deque(maxlen=100))

    def interrupt(self) -> None:
        self.turn_revision += 1
        self.speech = None
        if self.pending and not self.pending.attempted:
            self.pending = None

    def clear_context(self) -> None:
        self.last_intent = None
        self.last_capability = None
        self.clarification_expires = 0


class ConversationEngine:
    def __init__(self, banking: BankingService, approval_secret: str, audit_log: AuditLog | None = None):
        self.banking = banking
        self.approval_secret = approval_secret.encode()
        self.calls: dict[str, Call] = {}
        self.lock = threading.RLock()
        self.audit_log = audit_log

    def record(self, call: Call, event: str) -> None:
        timestamp = time.time()
        if self.audit_log is not None:
            self.audit_log.append(call.interaction, event, timestamp)
        call.audit.append({"event": event, "timestamp": timestamp})

    def start(self, language: str) -> tuple[str, Call]:
        with self.lock:
            now = time.monotonic()
            self.calls = {key: call for key, call in self.calls.items() if call.expires > now}
            if len(self.calls) >= 32:
                raise HTTPException(429, "Too many active calls")
            token = secrets.token_urlsafe(32)
            call = Call(secrets.token_urlsafe(18), language, now + 900)
            self.calls[token] = call
            self.record(call, "call.started")
            return token, call

    def get(self, token: str) -> Call:
        call = self.calls.get(token)
        if call is None or call.expires <= time.monotonic():
            raise HTTPException(404, "Call unavailable")
        return call

    def end(self, token: str) -> None:
        with self.lock:
            call = self.get(token)
            self.record(call, "call.ended")
            call.expires = 0
            call.challenge = None
            call.authenticated_until = 0
            call.agent_updates.clear()
            call.speech = None

    def begin_approval(self, call: Call) -> str:
        if len(self.approval_secret) < 24:
            raise HTTPException(503, "Simulated approval is disabled")
        if call.authenticated_until > time.monotonic():
            raise HTTPException(409, "Approval is already active")
        call.interrupt()
        call.clear_context()
        call.challenge = secrets.token_urlsafe(18)
        call.challenge_expires = time.monotonic() + 120
        self.record(call, "auth.requested")
        return call.challenge

    def require_operator(self, secret: str) -> None:
        if len(self.approval_secret) < 24 or not compare_digest(secret.encode(), self.approval_secret):
            raise HTTPException(403, "Approval denied")

    def approve(self, challenge: str, secret: str, profile: str | None = None) -> None:
        self.require_operator(secret)
        with self.lock:
            now = time.monotonic()
            for call in self.calls.values():
                if call.challenge == challenge and min(call.expires, call.challenge_expires) > now:
                    if getattr(self.banking, "approval_requires_profile", False):
                        if not profile or not self.banking.has_profile(profile):
                            raise HTTPException(400, "Select a valid official demo profile")
                        if call.principal not in (DEMO_PRINCIPAL, profile):
                            raise HTTPException(409, "Start a new session to change profiles")
                        call.principal = profile
                    call.interrupt()
                    call.clear_context()
                    self.record(call, "auth.approved")
                    call.challenge = None
                    call.authenticated_until = min(call.expires, now + 300)
                    return
        raise HTTPException(404, "Challenge unavailable")

    def read(self, call: Call, capability: Capability) -> str:
        return self.read_result(call, capability).display

    def read_result(self, call: Call, capability: Capability, speak: bool = False) -> BankingReply:
        self.require_approval(call)
        try:
            if speak and hasattr(self.banking, "read_result"):
                answer = self.banking.read_result(call.principal, capability, call.language)
            else:
                answer = BankingReply(self.banking.read(call.principal, capability))
        except BankingUnavailable:
            self.record(call, "banking.inputs_unavailable")
            raise HTTPException(503, "Approved banking inputs are unavailable") from None
        self.record(call, "banking.read")
        self.record(call, f"banking.read.{capability.value}")
        return answer

    def require_approval(self, call: Call) -> None:
        if call.authenticated_until <= time.monotonic():
            self.record(call, "banking.denied")
            raise HTTPException(403, "Independent simulated approval is required")

    def prepare_debit(self, call: Call, card_reference: str, action: DebitAction) -> dict[str, str]:
        self.require_approval(call)
        if call.pending and call.pending.attempted and call.pending.outcome is None:
            raise HTTPException(409, "Debit outcome requires reconciliation")
        call.pending = None
        ending = None
        try:
            if hasattr(self.banking, "preview_with_ending"):
                preview, revision, ending = self.banking.preview_with_ending(call.principal, card_reference, action)
            elif hasattr(self.banking, "preview_at_revision"):
                preview, revision = self.banking.preview_at_revision(call.principal, card_reference, action)
            else:
                preview = self.banking.preview_debit(call.principal, card_reference, action)
                revision = None
        except BankingUnavailable:
            self.record(call, "debit.policy_unavailable")
            raise HTTPException(503, "Approved debit-card policy or inputs are unavailable") from None
        pending = PendingAction(secrets.token_urlsafe(24), card_reference, action, time.monotonic() + 60, revision, ending=ending)
        call.pending = pending
        self.record(call, "debit.prepared")
        return {"confirmation_id": pending.confirmation_id, "preview": preview}

    def confirm_debit(self, call: Call, confirmation_id: str) -> str:
        self.require_approval(call)
        pending = call.pending
        if pending is None or pending.confirmation_id != confirmation_id or pending.expires <= time.monotonic():
            self.record(call, "debit.confirmation_rejected")
            raise HTTPException(409, "Debit confirmation is stale or invalid")
        if pending.attempted:
            if pending.outcome is not None:
                return pending.outcome
            raise HTTPException(409, "Debit outcome requires reconciliation")
        pending.attempted = True
        call.interrupt()
        call.clear_context()
        self.record(call, "debit.commit_requested")
        try:
            arguments = (call.principal, pending.card_reference, pending.action, pending.confirmation_id)
            if pending.revision is None:
                result = self.banking.commit_debit(*arguments)
            else:
                result = self.banking.commit_at_revision(*arguments, expected_revision=pending.revision)
        except Exception:
            self.record(call, "debit.outcome_unknown")
            raise HTTPException(503, "Debit outcome could not be verified") from None
        pending.outcome = result
        self.record(call, "debit.outcome_verified")
        self.record(call, f"debit.{pending.action.value}")
        return result

    def issue_speech(self, call: Call, text: str | None, *, expires: float | None = None,
                     public_knowledge: bool = False, public_prompt: bool = False) -> SpokenReply | None:
        call.speech = None
        if not text or len(text) > 3500:
            return None
        needs_approval = not (public_knowledge or public_prompt)
        if needs_approval:
            self.require_approval(call)
        access_expires = call.authenticated_until if needs_approval else call.expires
        until = min(access_expires, time.monotonic() + 30, expires or call.expires)
        call.speech = SpokenReply(secrets.token_urlsafe(20), text, call.turn_revision, until,
                                  "en" if public_knowledge else call.language, needs_approval)
        return call.speech

    def debit_narration(self, call: Call, *, verified: bool) -> SpokenReply | None:
        pending = call.pending
        if not pending or not pending.ending or (verified and pending.outcome is None):
            return None
        text = debit_speech(pending.action, pending.ending, call.language, verified)
        return self.issue_speech(call, text, expires=pending.expires)

    def get_speech(self, call: Call, speech_id: str) -> SpokenReply:
        speech = call.speech
        if speech is None or speech.id != speech_id or speech.requires_approval:
            self.require_approval(call)
        if speech is None or speech.id != speech_id or speech.revision != call.turn_revision or speech.expires <= time.monotonic():
            raise HTTPException(404, "Local spoken reply unavailable")
        return speech

    def answer(self, call: Call, question: str) -> str:
        return self.knowledge_result(call, question).display

    def knowledge_result(self, call: Call, question: str, speak: bool = False) -> BankingReply:
        if speak and hasattr(self.banking, "knowledge_result"):
            result = self.banking.knowledge_result(question)
        else:
            answer = self.banking.approved_answer(question)
            result = BankingReply(answer) if answer is not None else None
        self.record(call, "knowledge.answered" if result is not None else "knowledge.unavailable")
        if result is None:
            raise HTTPException(503, "An approved answer is unavailable. You can request human handover.")
        return result

    def request_handoff(self, call: Call) -> None:
        call.interrupt()
        call.clear_context()
        if not call.handoff:
            call.handoff = True
            self.record(call, "handoff.requested")

    def handover_queue(self, secret: str) -> list[dict[str, str]]:
        self.require_operator(secret)
        with self.lock:
            now = time.monotonic()
            return [{"interaction": call.interaction, "language": call.language,
                     "status": "accepted" if call.handoff_accepted else "requested"}
                    for call in self.calls.values() if call.handoff and call.expires > now]

    def accept_handover(self, interaction: str, secret: str) -> None:
        self.require_operator(secret)
        with self.lock:
            for call in self.calls.values():
                if call.interaction == interaction and call.handoff and call.expires > time.monotonic():
                    if not call.handoff_accepted:
                        self.record(call, "handoff.accepted")
                        call.handoff_accepted = True
                    return
        raise HTTPException(404, "Handover request unavailable")

    def send_agent_update(self, interaction: str, secret: str, text: str) -> None:
        self.require_operator(secret)
        if not text.strip():
            raise HTTPException(422, "Enter an update")
        with self.lock:
            for call in self.calls.values():
                if call.interaction == interaction and call.handoff_accepted and call.expires > time.monotonic():
                    self.record(call, "handoff.agent_update")
                    call.agent_updates.append(text.strip())
                    return
        raise HTTPException(404, "Accepted handover unavailable")
