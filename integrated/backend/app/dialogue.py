import re
import unicodedata
from time import monotonic, perf_counter
from enum import StrEnum

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, ValidationError

from . import intent_terms as terms
from .banking import Capability, DebitAction
from .conversation import Call, ConversationEngine


class Intent(StrEnum):
    PUBLIC = "public"
    HANDOFF = "handoff"
    SCAM = "scam"
    CANCEL = "cancel"
    APPROVAL = "approval"
    HELP = "help"
    DEBIT_ACTION = "debit_action"
    DEBIT_BLOCK_CHOICE = "debit_block_choice"
    DEBIT_CARD_CLARIFY = "debit_card_clarify"
    DEBIT_DURATION_CLARIFY = "debit_duration_clarify"
    DEBIT_ONLINE_CLARIFY = "debit_online_clarify"
    READ = "read"


DEBIT_CLARIFICATIONS = {
    Intent.DEBIT_BLOCK_CHOICE, Intent.DEBIT_CARD_CLARIFY,
    Intent.DEBIT_DURATION_CLARIFY, Intent.DEBIT_ONLINE_CLARIFY,
}


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    intent: Intent
    capability: Capability | None = None
    action: DebitAction | None = None


class ClarificationOption(BaseModel):
    label: str
    request: str


class TurnResult(BaseModel):
    answer: str
    confirmation_id: str | None = None
    speech_id: str | None = None
    spoken_caption: str | None = None
    local_display_only: bool = False
    inference_ms: float | None = None
    intent_ms: float | None = None
    kb_ms: float | None = None
    validation_ms: float | None = None
    clarification_options: list[ClarificationOption] | None = None


STATUS = {
    "handoff": (
        "I requested human handover. A representative has not joined.",
        "मैंने प्रतिनिधि से बात करने का अनुरोध भेजा है। अभी कोई प्रतिनिधि नहीं जुड़ा है।",
        "मैंने human handover request की है। अभी कोई representative नहीं जुड़ा है।",
    ),
    "scam": (
        "Do not share an OTP, PIN, or password. End the suspicious call and contact your bank through an official channel.",
        "ओटीपी, पिन या पासवर्ड साझा न करें। संदिग्ध कॉल बंद करें और बैंक के आधिकारिक माध्यम से संपर्क करें।",
        "OTP, PIN या password share न करें। Suspicious call बंद करें और bank के official channel से बात करें।",
    ),
    "denied": (
        "Tap Request approval. Ask the operator to approve your demo session. Then ask me again.",
        "पहले रिक्वेस्ट अप्रूवल दबाएँ। डेमो के लिए ऑपरेटर से मंज़ूरी लें। फिर अपना सवाल दोबारा पूछें।",
        "पहले रिक्वेस्ट अप्रूवल पर टैप करें। ऑपरेटर से डेमो का अप्रूवल लें। फिर मुझसे दोबारा पूछें।",
    ),
    "unavailable": (
        "I don't have approved banking information for that request. You can request human handover.",
        "इस अनुरोध के लिए मेरे पास स्वीकृत बैंकिंग जानकारी नहीं है। आप प्रतिनिधि की सहायता माँग सकते हैं।",
        "इस request के लिए approved banking information उपलब्ध नहीं है। आप human handover माँग सकते हैं।",
    ),
    "clarify": (
        "Please tell me which banking service or card action you need.",
        "कृपया बताएँ कि आपको कौन सी बैंकिंग सेवा या कार्ड कार्रवाई चाहिए।",
        "बताइए आपको कौन सी banking service या card action चाहिए।",
    ),
    "debit_block_choice": (
        "Block your debit card temporarily or permanently?",
        "डेबिट कार्ड कैसे ब्लॉक करना है? अस्थायी या स्थायी?",
        "डेबिट कार्ड कैसे ब्लॉक करना है? टेम्पररी या परमानेंट?",
    ),
    "debit_card_clarify": (
        "Did you mean your debit card? Say check settings, block my debit card, or online payments.",
        "क्या आप डेबिट कार्ड की बात कर रहे हैं? आप कह सकते हैं, सेटिंग देखें, मेरा डेबिट कार्ड ब्लॉक करें, या ऑनलाइन भुगतान।",
        "क्या आप डेबिट कार्ड की बात कर रहे हैं? आप बोल सकते हैं, सेटिंग देखें, मेरा डेबिट कार्ड ब्लॉक करें, या ऑनलाइन पेमेंट।",
    ),
    "debit_duration_clarify": (
        "I may have misheard you. Do you want a temporary block or a permanent block?",
        "मुझे ठीक से सुनाई नहीं दिया। अस्थायी ब्लॉक चाहिए या स्थायी ब्लॉक?",
        "मुझे ठीक से सुनाई नहीं दिया। टेम्पररी ब्लॉक चाहिए या परमानेंट ब्लॉक?",
    ),
    "debit_online_clarify": (
        "For online payments on your debit card, say turn on, turn off, or check settings.",
        "डेबिट कार्ड पर ऑनलाइन भुगतान चालू करना है या बंद? आप सेटिंग भी देख सकते हैं।",
        "डेबिट कार्ड पर ऑनलाइन पेमेंट चालू करना है या बंद? आप सेटिंग भी चेक कर सकते हैं।",
    ),
    "cancel": ("I cleared the pending request.", "लंबित अनुरोध हटा दिया गया है।", "Pending request हटा दी है।"),
}

_OPTIONS = {
    "settings": (("Check card settings", "कार्ड सेटिंग देखें", "Check card settings"), "check my debit card"),
    "temporary": (("Temporary block", "अस्थायी ब्लॉक", "Temporary block"), "temporarily block my debit card"),
    "permanent": (("Permanent block", "स्थायी ब्लॉक", "Permanent block"), "permanently block my debit card"),
    "online": (("Online payments", "ऑनलाइन भुगतान", "Online payments"), "online payments on my debit card"),
    "enable": (("Enable online payments", "ऑनलाइन भुगतान चालू", "Enable online payments"), "enable ECOM on my debit card"),
    "disable": (("Disable online payments", "ऑनलाइन भुगतान बंद", "Disable online payments"), "disable ECOM on my debit card"),
    "cancel": (("Cancel", "रद्द करें", "Cancel"), "cancel"),
}

_CHOICES = {
    Intent.DEBIT_CARD_CLARIFY: ("settings", "temporary", "permanent", "online", "cancel"),
    Intent.DEBIT_BLOCK_CHOICE: ("temporary", "permanent", "online", "cancel"),
    Intent.DEBIT_DURATION_CLARIFY: ("temporary", "permanent", "online", "cancel"),
    Intent.DEBIT_ONLINE_CLARIFY: ("enable", "disable", "settings", "cancel"),
}

SENSITIVE = re.compile(r"\d(?:[ -]?\d){5,}|(?:sk[-_]|AIza)[A-Za-z0-9_-]{12,}|\b(?:otp|pin|cvv|password)\s*(?:is|=|:)\s*\S+", re.I)


DIGIT_WORDS = dict(zip(("शून्य", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ"), "0123456789"))
DIGIT_WORDS.update(zip(("zero", "ek", "do", "teen", "char", "paanch", "chhah", "saat", "aath", "nau"), "0123456789"))
END_DIGITS = re.compile(r"((?:ending|अंतिम अंक) )([0-9a-zअ-ह़-्]+(?: [0-9a-zअ-ह़-्]+){3})(?=$|[ .?!।])")


def remove_roman_marks(text: str) -> str:
    return "".join(character for character in unicodedata.normalize("NFD", text)
                   if not unicodedata.combining(character))


def normalise_banking_text(text: str) -> str:
    clean = unicodedata.normalize("NFKC", text).casefold()
    clean = clean.translate({0x200C: None, 0x200D: None})
    # Normalize Roman Hindi diacritics while preserving Devanagari vowel signs.
    clean = re.sub(r"[\u00c0-\u024f\u1e00-\u1eff]+", lambda match: remove_roman_marks(match[0]), clean)
    clean = "".join(str(unicodedata.decimal(ch)) if ch.isdecimal() else ch for ch in clean)
    clean = " ".join(clean.replace("’", "'").replace(",", " ").strip(" .?!।").split())

    def ending(match: re.Match[str]) -> str:
        words = match[2].split()
        if any(word not in DIGIT_WORDS and (len(word) != 1 or not word.isascii() or not word.isdigit()) for word in words):
            return match[0]
        return match[1] + "".join(DIGIT_WORDS.get(word, word) for word in words)

    return END_DIGITS.sub(ending, clean)


CHANNEL = r"ecom|e com|ई कॉम|online payments?|ऑनलाइन भुगतान|pos|p o s|पी ओ एस|atm|a t m|ए टी एम"
REQUEST_PREFIX = r"(?:(?:please|could you|can you|i want to|i need to|i would like to|i'd like to) )?"


def _channel_proposal(clean: str, previous: str | None) -> Proposal | None:
    if previous == Intent.DEBIT_ONLINE_CLARIFY:
        short = re.fullmatch(
            r"(?:please )?(?P<verb>enable|disable|turn on|turn off|चालू|बंद|chalu|band)"
            r"(?: (?:online payments|ecom|them|it|करें|कर दो|kar do|कर दीजिए))?(?: please)?",
            clean,
        )
        if short:
            operation = "enable" if short["verb"] in {"enable", "turn on", "चालू", "chalu"} else "disable"
            return Proposal(intent=Intent.DEBIT_ACTION, action=DebitAction(f"{operation}_ecom"))
    request = re.fullmatch(
        rf"{REQUEST_PREFIX}(?P<verb>enable|disable|turn on|turn off) "
        rf"(?P<channel>{CHANNEL}) (?:on|for) my debit card(?: please)?",
        clean,
    )
    if request is None:
        request = re.fullmatch(
            rf"(?:मेरे डेबिट कार्ड का|मेरे debit card का|mere debit card ka) "
            rf"(?P<channel>{CHANNEL}) (?P<verb>चालू|बंद|chalu|band)(?: कर (?:दीजिए|दो)| kar (?:dijiye|do))",
            clean,
        )
    if request is None:
        return None
    channel = {
        "e com": "ecom", "ई कॉम": "ecom", "p o s": "pos", "पी ओ एस": "pos", "a t m": "atm", "ए टी एम": "atm",
        "online payment": "ecom", "online payments": "ecom", "ऑनलाइन भुगतान": "ecom",
    }.get(request["channel"], request["channel"])
    operation = "enable" if request["verb"] in {"enable", "turn on", "चालू", "chalu"} else "disable"
    return Proposal(intent=Intent.DEBIT_ACTION, action=DebitAction(f"{operation}_{channel}"))


def _debit_proposal(clean: str, words: tuple[str, ...], previous: str | None) -> Proposal | None:
    temporary = terms.match(words, terms.TEMPORARY)
    permanent = terms.match(words, terms.PERMANENT)
    if temporary == permanent:
        return None
    # A short choice is only meaningful after an explicit request to block a
    # debit card. It can generate a preview, never a commit.
    if previous in (Intent.DEBIT_BLOCK_CHOICE, Intent.DEBIT_DURATION_CLARIFY) and re.fullmatch(
        r"(?:(?:please|only|actually) )?(?:temporary|temporarily|permanent|permanently|for now)"
        r"(?: block)?(?: please)?"
        r"|(?:block it|make it) (?:temporarily|permanently|temporary|permanent|for now)"
        r"|(?:अस्थायी|स्थायी|टेम्पररी|परमानेंट)(?: रूप से| ब्लॉक)?"
        r"(?: कर (?:दीजिए|दो))?"
        r"|(?:temporary|permanent) block (?:कर दीजिए|कर दो|kar dijiye|kar do)",
        clean,
    ):
        return Proposal(intent=Intent.DEBIT_ACTION, action=DebitAction.TEMPORARY_BLOCK if temporary else DebitAction.PERMANENT_BLOCK)
    # A follow-up can revise a debit preview, but never commit it.
    correction = previous == Intent.DEBIT_ACTION and re.fullmatch(
        r"(?:(?:actually|instead) )?(?:make it (?:temporary|permanent)|(?:temporary|permanent) block कर दीजिए)"
        r"|(?:मेरा मतलब )?(?:अस्थायी|स्थायी) कर (?:दीजिए|दो)"
        r"|(?:mera matlab )?(?:temporary|permanent) kar dijiye",
        clean,
    )
    request = re.fullmatch(
        rf"{REQUEST_PREFIX}"
        r"(?:(?:temporarily|permanently) block my (?:debit )?card"
        r"|block my (?:debit )?card (?:temporarily|permanently|for now))(?: please)?"
        r"|(?:मेरा|मेरे) डेबिट कार्ड (?:अस्थायी|स्थायी) रूप से ब्लॉक (?:करें|करो|कर दीजिए)"
        r"|(?:मेरा|mera) debit card (?:temporarily|permanently|temporary|permanent) block (?:कर दीजिए|कर दो|kar dijiye|kar do)"
        r"|mera debit card (?:asthai|sthai) roop se block (?:karein|karen)",
        clean,
    )
    if not correction and not request:
        return None
    return Proposal(intent=Intent.DEBIT_ACTION, action=DebitAction.TEMPORARY_BLOCK if temporary else DebitAction.PERMANENT_BLOCK)


def _debit_clarification(clean: str, previous: str | None) -> Proposal | None:
    # Keep likely duration errors and context changes in the clarification
    # path. These spellings are never resolved to a DebitAction.
    if previous in DEBIT_CLARIFICATIONS and re.fullmatch(
        r"(?:perment|permanant|permenent|permanent|permanently|temporary|temporarily|temp|परमानेंट|स्थायी|अस्थायी)"
        r"(?: block)?",
        clean,
    ):
        return Proposal(intent=Intent.DEBIT_DURATION_CLARIFY)
    if clean in {"online", "online payments", "online payment", "ecom", "e com", "ऑनलाइन", "ऑनलाइन भुगतान", "ऑनलाइन पेमेंट"} or re.fullmatch(
        r"(?:online payments?|ecom) (?:on|for) my debit card|(?:my )?debit card (?:online payments?|ecom)",
        clean,
    ):
        return Proposal(intent=Intent.DEBIT_ONLINE_CLARIFY)
    # Recognize complete unqualified block requests in supported languages.
    # Missing block duration is a question, not an assumed action.
    if re.fullmatch(
        rf"{REQUEST_PREFIX}"
        r"(?:block (?:my|the) debit card|debit card block(?: it)?)(?: please)?"
        r"|(?:मेरा|मेरे) (?:डेबिट कार्ड|debit card)(?: को)? (?:ब्लॉक|block) (?:करें|करो|कर दीजिए|कर दो)"
        r"|(?:mera|mere) debit card(?: ko)? block (?:karo|karein|kar do|kar dijiye)",
        clean,
    ):
        return Proposal(intent=Intent.DEBIT_BLOCK_CHOICE)
    # Common misheard card references only trigger recovery. These spellings
    # must never be substituted into a proposal that can change a card.
    if clean == "debit" or re.fullmatch(
        rf"{REQUEST_PREFIX}"
        r"(?:(?:temporarily|permanently) )?block (?:my|the) (?:depit|debt) card"
        r"(?: temporarily| permanently| for now)?(?: please)?"
        r"|(?:depit|debt) card(?: block(?: it)?)?",
        clean,
    ):
        return Proposal(intent=Intent.DEBIT_CARD_CLARIFY)
    if re.fullmatch(r"block (?:[a-z']+ ){1,4}card", clean) and not re.search(
        r"\b(?:credit|prepaid|atm|gift|travel|forex|business|his|her|their|your|another)\b", clean
    ):
        return Proposal(intent=Intent.DEBIT_CARD_CLARIFY)
    return None


def clear_intent(text: str, previous: str | None = None, capability: Capability | None = None) -> Proposal | None:
    """Propose a single supported intent from finalized text. Shield authorises all banking."""
    clean = normalise_banking_text(text)
    words = terms.tokens(clean)
    if not words:
        return None
    if re.search(r"\b(?:otp|pin|cvv|password|phishing|scam)\b|ओटीपी|पासवर्ड|धोखाधड़ी", clean):
        return Proposal(intent=Intent.SCAM)
    if terms.match(words, terms.CANCEL):
        if not terms.match(words, terms.NEGATION) or clean in {"never mind", "never mind please"}:
            return Proposal(intent=Intent.CANCEL)
        return None
    if terms.match(words, terms.NEGATION):
        if previous == Intent.DEBIT_ACTION or previous in DEBIT_CLARIFICATIONS:
            return Proposal(intent=Intent.CANCEL)
        return None
    if terms.match(words, terms.OUT_OF_SCOPE):
        return None
    if previous in DEBIT_CLARIFICATIONS and re.fullmatch(
        r"(?:please )?(?:(?:check|show|read) )?(?:(?:my|the) )?(?:current )?(?:card )?settings(?: please)?"
        r"|(?:कार्ड )?सेटिंग(?: देखें| दिखाइए)?|settings (?:देखें|दिखाओ|dikhao)",
        clean,
    ):
        return Proposal(intent=Intent.READ, capability=Capability.DEBIT_CARDS)
    action = _channel_proposal(clean, previous) or _debit_proposal(clean, words, previous) or _debit_clarification(clean, previous)
    if action or terms.match(words, terms.CONTROL + terms.TEMPORARY + terms.PERMANENT):
        return action

    candidates = [product for product, vocabulary in terms.WORKFLOWS.items() if terms.match(words, vocabulary)]
    human = terms.match(words, terms.HANDOVER_PERSON) and terms.match(words, terms.HANDOVER_REQUEST)
    if human:
        return Proposal(intent=Intent.HANDOFF) if not candidates and not terms.match(words, terms.BALANCE) else None
    public = terms.match(words, terms.PUBLIC)
    correction = terms.match(words, terms.CORRECTION)
    owns = terms.match(words, terms.POSSESSIVE)
    if len(candidates) > 1:
        return None
    if public and not owns:
        return Proposal(intent=Intent.PUBLIC)
    if candidates and (owns or correction or terms.match(words, terms.REQUEST) or len(words) <= 3):
        return Proposal(intent=Intent.READ, capability=candidates[0])
    if not candidates and terms.match(words, terms.BALANCE) and (
        owns or terms.match(words, terms.REQUEST) or clean in {"balance", "बैलेंस", "and the balance", "what about the balance"}
    ):
        return Proposal(intent=Intent.READ, capability=Capability.SAVINGS)
    follow_up = re.fullmatch(
        r"(?:and |what about |when is )?(?:the |its )?(?:interest rate|rate|maturity|due date|outstanding|remaining)"
        r"|(?:aur |iska |uska )?(?:byaaj|byaj|due date)(?: kitna hai| kab hai)?"
        r"|(?:और |इसकी |इसका )?(?:ब्याज|परिपक्वता|बकाया)(?: कितना है| कब है)?",
        clean,
    )
    if previous == Intent.READ and not candidates and follow_up and capability in {
        Capability.FIXED_DEPOSITS, Capability.LOANS, Capability.CREDIT_CARDS,
    }:
        return Proposal(intent=Intent.READ, capability=capability)
    if correction:
        return None
    if public or re.match(r"^(?:what is |what are |tell me about |explain )", clean):
        return Proposal(intent=Intent.PUBLIC)
    return None


def status(key: str, language: str) -> TurnResult:
    index = {"en": 0, "hi": 1, "hinglish": 2}[language]
    choices = [
        ClarificationOption(label=_OPTIONS[choice][0][index], request=_OPTIONS[choice][1])
        for choice in _CHOICES.get(key, ())
    ]
    return TurnResult(answer=STATUS[key][index], clarification_options=choices or None)


class Dialogue:
    def __init__(self, engine: ConversationEngine, _legacy_model=None, *, test_classifier=None):
        self.engine = engine
        self.test_classifier = test_classifier

    def invalidate_preview(self, token: str) -> None:
        with self.engine.lock:
            self.engine.get(token).interrupt()

    async def turn(self, token: str, text: str, *, speak: bool = False,
                   expected_revision: int | None = None) -> TurnResult:
        with self.engine.lock:
            call = self.engine.get(token)
            if expected_revision is not None and call.turn_revision != expected_revision:
                raise HTTPException(409, "A newer turn replaced this request")
            language = call.language
            previous = call.last_intent
            if (previous in DEBIT_CLARIFICATIONS or previous == Intent.DEBIT_ACTION) and call.clarification_expires <= monotonic():
                previous = None
            previous_capability = call.last_capability
            self.invalidate_preview(token)
            call.clear_context()
            revision = call.turn_revision
        text = text.strip()
        if not text or len(text) > 500:
            self._clear_context(token, revision)
            return status("clarify", language)
        if SENSITIVE.search(text):
            self._clear_context(token, revision)
            return status("scam", language)
        classification_start = perf_counter()
        direct = clear_intent(text, previous, previous_capability)
        intent_ms = (perf_counter() - classification_start) * 1000
        if self.test_classifier is not None:
            try:
                direct = Proposal.model_validate_json(await self.test_classifier(text))
            except ValidationError:
                self._clear_context(token, revision)
                return status("clarify", language)
        if direct is None:
            self._clear_context(token, revision)
            response = status("clarify", language)
            response.intent_ms = intent_ms
            return response
        validation_start = perf_counter()
        result = self.apply(token, revision, text, language, direct, speak=speak)
        result.inference_ms = 0
        result.intent_ms = intent_ms
        result.validation_ms = max(0, (perf_counter() - validation_start) * 1000 - (result.kb_ms or 0))
        return result

    def _clear_context(self, token: str, revision: int) -> None:
        with self.engine.lock:
            call = self.engine.get(token)
            if call.turn_revision == revision:
                call.clear_context()

    def apply(self, token: str, revision: int, text: str, language: str, proposal: Proposal, *, speak: bool = False) -> TurnResult:
        with self.engine.lock:
            call = self.engine.get(token)
            if call.turn_revision != revision:
                raise HTTPException(409, "A newer turn replaced this request")
            call.last_intent = proposal.intent.value
            call.last_capability = proposal.capability if proposal.intent == Intent.READ else None
            call.clarification_expires = monotonic() + 60 if proposal.intent in DEBIT_CLARIFICATIONS else 0
            try:
                if proposal.intent in DEBIT_CLARIFICATIONS:
                    result = status(proposal.intent.value, language)
                    speech = self.engine.issue_speech(call, result.answer, public_prompt=True) if speak else None
                    if speech:
                        result.speech_id = speech.id
                        result.spoken_caption = speech.text
                    return result
                if proposal.intent == Intent.READ and proposal.capability:
                    answer = self.engine.read_result(call, proposal.capability, speak)
                    speech = self.engine.issue_speech(call, answer.narration) if speak else None
                    return TurnResult(answer=answer.display, local_display_only=True,
                                      speech_id=speech.id if speech else None,
                                      spoken_caption=speech.text if speech else None)
                if proposal.intent == Intent.PUBLIC:
                    retrieval = perf_counter()
                    answer = self.engine.knowledge_result(call, text, speak)
                    speech = self.engine.issue_speech(call, answer.narration, public_knowledge=True) if speak else None
                    return TurnResult(answer=answer.display, local_display_only=True,
                                      kb_ms=(perf_counter() - retrieval) * 1000,
                                      speech_id=speech.id if speech else None,
                                      spoken_caption=speech.text if speech else None)
                if proposal.intent == Intent.DEBIT_ACTION and proposal.action:
                    # A bank adapter must resolve the default through ownership and reject ambiguity.
                    preview = self.engine.prepare_debit(call, "default", proposal.action)
                    # Speech onset retires the old confirmation. Keep only a bounded
                    # duration-correction window for a successful block preview.
                    if call.pending and proposal.action in (DebitAction.TEMPORARY_BLOCK, DebitAction.PERMANENT_BLOCK):
                        call.clarification_expires = call.pending.expires
                    speech = self.engine.debit_narration(call, verified=False) if speak else None
                    return TurnResult(answer=preview["preview"], confirmation_id=preview["confirmation_id"],
                                      local_display_only=getattr(self.engine.banking, "private_data", False),
                                      speech_id=speech.id if speech else None,
                                      spoken_caption=speech.text if speech else None)
                if proposal.intent == Intent.HANDOFF:
                    self.engine.request_handoff(call)
                if proposal.intent == Intent.APPROVAL:
                    return self._approval_help(call, language, speak)
                return status(
                    proposal.intent.value if proposal.intent in (Intent.HANDOFF, Intent.SCAM, Intent.CANCEL) else "clarify",
                    language,
                )
            except HTTPException as error:
                if error.status_code == 403:
                    return self._approval_help(call, language, speak)
                if error.status_code == 503:
                    return status("unavailable", language)
                raise

    def _approval_help(self, call: Call, language: str, speak: bool) -> TurnResult:
        result = status("denied", language)
        if speak:
            # Only this fixed instruction is public. No banking fields or user text.
            speech = self.engine.issue_speech(call, result.answer, public_prompt=True)
            if speech:
                result.speech_id = speech.id
                result.spoken_caption = speech.text
        return result
