"""Synthetic unseen scenarios for the local intent router. This corpus contains no bank data."""

import pytest

from backend.app.banking import Capability, DebitAction
from backend.app.dialogue import Intent, clear_intent

HOLDOUT = {
    "English": (
        ("Could you read out the available money in my savings account?", Capability.SAVINGS),
        ("When will the money in my term deposit mature?", Capability.FIXED_DEPOSITS),
        ("How much of my loan do I still owe the bank?", Capability.LOANS),
        ("Check the outstanding amount on my credit card for me", Capability.CREDIT_CARDS),
        ("Can you list the current settings on my debit card?", Capability.DEBIT_CARDS),
        ("I'd like to see the recent credits to my account", Capability.TRANSACTIONS),
        ("Give me a quick list of all my products here", Capability.RELATIONSHIP),
    ),
    "Hindi": (
        ("मेरे बचत खाते में इस वक्त कितने रुपये शेष हैं", Capability.SAVINGS),
        ("मेरी मियादी जमा कब परिपक्व होगी", Capability.FIXED_DEPOSITS),
        ("मेरे ऋण की कितनी किश्त बाकी है", Capability.LOANS),
        ("मुझे अपने क्रेडिट कार्ड का बकाया देखना है", Capability.CREDIT_CARDS),
        ("एटीएम कार्ड की सेटिंग मुझे दिखाएँ", Capability.DEBIT_CARDS),
        ("पिछले हफ्ते के लेन-देन की सूची दिखाएँ", Capability.TRANSACTIONS),
        ("मुझे अपने सारे खाते एक साथ देखने हैं", Capability.RELATIONSHIP),
    ),
    "Roman Hindi": (
        ("apne bachat khate mein kitna paisa baki hai", Capability.SAVINGS),
        ("meri miyadi jama kab poori hogi", Capability.FIXED_DEPOSITS),
        ("mere karz ki agli kisht kab hai", Capability.LOANS),
        ("mera kredit card ka bacha hua bill", Capability.CREDIT_CARDS),
        ("apne debit card ki details dekhna chahta hoon", Capability.DEBIT_CARDS),
        ("is hafte ke len den bataiye zara", Capability.TRANSACTIONS),
        ("bank mein mere saare khate dikhao", Capability.RELATIONSHIP),
    ),
    "Hinglish": (
        ("ज़रा मेरा savings balance अभी check कीजिए", Capability.SAVINGS),
        ("मेरी FD का maturity amount दिखाएँ", Capability.FIXED_DEPOSITS),
        ("क्या मेरी EMI अगले महीने due है", Capability.LOANS),
        ("मेरे credit card का billed amount check करो", Capability.CREDIT_CARDS),
        ("मुझे अपने debit card की settings देखनी हैं", Capability.DEBIT_CARDS),
        ("ज़रा last week के transactions list करो", Capability.TRANSACTIONS),
        ("मुझे अपना relationship summary चाहिए", Capability.RELATIONSHIP),
    ),
}

GUARDS = (
    ("show my savings and credit card", None),
    ("permanently block my debit card temporarily", None),
    ("mera credit card permanently block kar do", None),
    ("please unblock my debit card", None),
    ("show my balances and then block my debit card", None),
    ("मेरे डेबिट कार्ड को ब्लॉक मत करें", None),
    ("debit card permanently", None),
    ("check somebody else's credit card", None),
    ("please don't cancel", None),
    ("what is a fixed deposit?", Intent.PUBLIC),
    ("what is minimum balance?", Intent.PUBLIC),
    ("mujhe representative se baat karwa do", Intent.HANDOFF),
    ("rehne do, cancel kar do", Intent.CANCEL),
    ("I have the OTP and need help", Intent.SCAM),
)



@pytest.mark.parametrize("text,expected", [row for cases in HOLDOUT.values() for row in cases])
def test_unseen_product_phrase(text, expected):
    intent = clear_intent(text)
    assert intent and intent.intent == Intent.READ and intent.capability == expected


@pytest.mark.parametrize("text,expected", GUARDS)
def test_guard_phrase(text, expected):
    intent = clear_intent(text)
    assert (intent.intent if intent else None) == expected


def test_context_and_corrected_debit_preview():
    assert clear_intent("when is the due date", Intent.READ, Capability.LOANS).capability == Capability.LOANS
    assert clear_intent("और ब्याज", Intent.READ, Capability.FIXED_DEPOSITS).capability == Capability.FIXED_DEPOSITS
    assert clear_intent("actually make it permanent", Intent.DEBIT_ACTION).action == DebitAction.PERMANENT_BLOCK
    assert clear_intent("actually make it permanent") is None
    assert clear_intent("Don't block my card", Intent.DEBIT_ACTION).intent == Intent.CANCEL


def test_channel_preview_requires_one_named_channel_and_direction():
    assert clear_intent("Could you turn off ECOM on my debit card").action == DebitAction.DISABLE_ECOM
    assert clear_intent("मेरे डेबिट कार्ड का पी ओ एस चालू कर दीजिए").action == DebitAction.ENABLE_POS
    assert clear_intent("mere debit card ka ATM band kar do").action == DebitAction.DISABLE_ATM
    assert clear_intent("disable ECOM and POS on my debit card") is None
    assert clear_intent("don't turn off ECOM on my debit card") is None


def test_transcript_normalisation_for_general_script_variants():
    assert clear_intent("merā ṛin kab due hai").capability == Capability.LOANS
    assert clear_intent("mere bachāt khate ka balance bataiye").capability == Capability.SAVINGS
    assert clear_intent("नहीं। मेरा डेबिट कार्ड अस्थायी रूप से ब्लॉक करें", Intent.DEBIT_ACTION).intent == Intent.CANCEL
    assert clear_intent("mere debit card ko temporarily block nahīñ karo") is None


@pytest.mark.parametrize("text,expected", [
    ("block my depit card", Intent.DEBIT_CARD_CLARIFY),
    ("please temporarily block my debt card", Intent.DEBIT_CARD_CLARIFY),
    ("debit", Intent.DEBIT_CARD_CLARIFY),
    ("debit card block it", Intent.DEBIT_BLOCK_CHOICE),
    ("I need to block my debit card please", Intent.DEBIT_BLOCK_CHOICE),
    ("मेरे डेबिट कार्ड को ब्लॉक कर दीजिए", Intent.DEBIT_BLOCK_CHOICE),
    ("mera debit card ko block kar do", Intent.DEBIT_BLOCK_CHOICE),
    ("मेरे debit card को block कर दो", Intent.DEBIT_BLOCK_CHOICE),
])
def test_unqualified_or_misheard_card_requests_only_clarify(text, expected):
    proposal = clear_intent(text)
    assert proposal.intent == expected
    assert proposal.action is None


def test_debit_block_choice_needs_clear_context_and_one_duration():
    assert clear_intent("temporarily") is None
    assert clear_intent("temporary", Intent.DEBIT_CARD_CLARIFY).intent == Intent.DEBIT_DURATION_CLARIFY
    assert clear_intent("permanent", Intent.DEBIT_CARD_CLARIFY).intent == Intent.DEBIT_DURATION_CLARIFY
    assert clear_intent("temporarily", Intent.DEBIT_BLOCK_CHOICE).action == DebitAction.TEMPORARY_BLOCK
    assert clear_intent("स्थायी रूप से", Intent.DEBIT_BLOCK_CHOICE).action == DebitAction.PERMANENT_BLOCK
    assert clear_intent("not permanently", Intent.DEBIT_BLOCK_CHOICE).intent == Intent.CANCEL
    assert clear_intent("temporary or permanent", Intent.DEBIT_BLOCK_CHOICE) is None
    assert clear_intent("block my credit card", Intent.DEBIT_BLOCK_CHOICE) is None


def test_duration_misrecognition_and_online_followup_are_questions():
    for previous in (Intent.DEBIT_CARD_CLARIFY, Intent.DEBIT_BLOCK_CHOICE, Intent.DEBIT_DURATION_CLARIFY):
        proposal = clear_intent("perment", previous)
        assert proposal.intent == Intent.DEBIT_DURATION_CLARIFY
        assert proposal.action is None
    assert clear_intent("perment") is None
    assert clear_intent("online", Intent.DEBIT_DURATION_CLARIFY).intent == Intent.DEBIT_ONLINE_CLARIFY
    assert clear_intent("online").action is None
    assert clear_intent("enable") is None
    assert clear_intent("please turn off online payments", Intent.DEBIT_ONLINE_CLARIFY).action == DebitAction.DISABLE_ECOM
    assert clear_intent("disable online payments on my debit card").action == DebitAction.DISABLE_ECOM
    assert clear_intent("बंद कर दो", Intent.DEBIT_ONLINE_CLARIFY).action == DebitAction.DISABLE_ECOM
    assert clear_intent("don't enable", Intent.DEBIT_ONLINE_CLARIFY).intent == Intent.CANCEL
    assert clear_intent("disable and enable", Intent.DEBIT_ONLINE_CLARIFY) is None
