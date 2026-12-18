"""Local multilingual banking vocabulary and token-boundary matching."""

import re
from functools import lru_cache

from .banking import Capability


def tokens(text: str) -> tuple[str, ...]:
    # Danda and double danda delimit clauses, including negation before another command.
    return tuple(re.findall(r"[a-z0-9]+(?:'[a-z]+)?|[\u0900-\u0963\u0966-\u097f]+", text.replace("’", "'")))


def match(words: tuple[str, ...], phrases: tuple[str, ...]) -> bool:
    vocabulary = _phrase_tokens(phrases)
    return any(words[index:index + len(phrase)] == phrase
               for index in range(len(words)) for phrase in vocabulary)


@lru_cache(maxsize=64)
def _phrase_tokens(phrases: tuple[str, ...]) -> tuple[tuple[str, ...], ...]:
    return tuple(tokens(phrase) for phrase in phrases)


WORKFLOWS = {
    Capability.SAVINGS: (
        "savings", "saving account", "bachat", "बचत", "सेविंग्स", "सेविंग", "खाता शेष",
    ),
    Capability.FIXED_DEPOSITS: (
        "fixed deposit", "fixed deposits", "fd", "f d", "term deposit", "term deposits",
        "savadhi jama", "miyadi jama", "सावधि जमा", "मियादी जमा", "फिक्स्ड डिपॉजिट", "फिक्स्ड डिपॉज़िट", "एफ डी", "एफडी",
    ),
    Capability.LOANS: (
        "loan", "loans", "emi", "e m i", "kisht", "kist", "rin", "karz", "किस्त", "किश्त", "ऋण", "कर्ज", "लोन", "ईएमआई", "ई एम आई",
    ),
    Capability.CREDIT_CARDS: (
        "credit card", "credit cards", "creditcard", "kredit card", "क्रेडिट कार्ड", "क्रेडिट कार्ड्स", "क्रेडिट",
    ),
    Capability.DEBIT_CARDS: (
        "debit card", "debit cards", "debitcard", "डेबिट कार्ड", "डेबिट", "एटीएम कार्ड", "atm card",
    ),
    Capability.TRANSACTIONS: (
        "transaction", "transactions", "account activity", "recent credits", "recent debits",
        "len den", "lenden", "लेन देन", "लेनदेन", "ट्रांजैक्शन", "ट्रांजैक्शंस", "ट्रांजैक्शन्स", "ट्रांज़ैक्शन",
    ),
    Capability.RELATIONSHIP: (
        "relationship summary", "banking relationship", "all my accounts", "all my products",
        "saare khate", "sabhi khate", "saare products", "सभी खाते", "सारे खाते", "मेरे सभी खातों", "रिलेशनशिप समरी",
    ),
}
POSSESSIVE = ("my", "mine", "mera", "mere", "meri", "apna", "apne", "apni", "मेरा", "मेरे", "मेरी", "अपना", "अपने", "अपनी")
BALANCE = ("balance", "baki rakam", "kitna paisa", "बैलेंस", "बैलन्स", "शेष", "कितने रुपये")
REQUEST = (
    "show", "tell", "check", "read", "see", "list", "give", "fetch", "what", "when", "how much",
    "batao", "bata", "bataiye", "bataye", "batana", "batayiye", "batayenge", "dikhaiye", "dikhaie",
    "dikhao", "dikha", "dikhai hai", "kitna", "kitni", "kab", "kya", "chahiye", "dekhna",
    "बताइए", "बताओ", "बता", "बताएं", "बताएँ", "बताएंगे", "बताएगे", "बताइएगे", "बताइएे", "दिखाइए",
    "दिखाओ", "दिखा", "दिखाएं", "दिखाएँ", "कितना", "कितनी", "कितने", "कब", "क्या", "चाहिए", "देखना",
)
PUBLIC = (
    "what is", "what are", "how do i", "what does", "explain", "tell me about",
    "ka matlab", "kaise khol", "kya hota hai", "क्या होता है", "क्या होती है", "का मतलब", "कैसे खोल",
)
CANCEL = (
    "cancel", "stop", "never mind", "forget it", "leave it", "rehne do", "rahne do", "radd karo", "ruk jao",
    "रद्द", "रहने दो", "रुक जाइए", "रुको", "रुकिए",
)
NEGATION = ("not", "don't", "dont", "do not", "never", "no", "nahi", "nahin", "mat", "नहीं", "नही", "मत", "ना")
CORRECTION = ("actually", "instead", "rather", "i meant", "mera matlab", "मेरा मतलब", "असल में", "की जगह", "ki jagah", "बल्कि")
TEMPORARY = ("temporary", "temporarily", "for now", "asthai", "asthayi", "अस्थायी", "टेम्पररी")
PERMANENT = ("permanent", "permanently", "sthai", "sthayi", "स्थायी", "परमानेंट")
BLOCK = ("block", "ब्लॉक")
CONTROL = BLOCK + (
    "unblock", "अनब्लॉक", "enable", "disable", "freeze", "unfreeze", "lock", "unlock",
    "turn off", "turn on", "बंद करो", "चालू करो", "band karo", "replace", "replacement",
)
HANDOVER_PERSON = ("human", "representative", "agent", "karmachari", "pratinidhi", "प्रतिनिधि", "कर्मचारी", "एजेंट")
HANDOVER_REQUEST = ("speak", "talk", "transfer", "connect", "baat", "jodo", "बात", "जोड़िए", "मिलाइए", "ट्रांसफर")
OUT_OF_SCOPE = (
    "transfer money", "send money", "make a payment", "withdraw", "deposit money", "reset pin", "replace",
    "somebody else's", "someone else's", "kisi aur ka", "mere dost ka", "meri dost ka", "किसी और का", "मेरे दोस्त का",
)
