"""Deterministic speech from validated fields returned by the local bank adapter."""

from datetime import date
import re

from .banking import DebitAction

EN_SMALL = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
            "fifteen sixteen seventeen eighteen nineteen").split()
EN_TENS = ("zero ten twenty thirty forty fifty sixty seventy eighty ninety").split()
HI_SMALL = (
    "शून्य एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस "
    "बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस "
    "पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस सैंतालीस "
    "अड़तालीस उनचास पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ इकसठ बासठ तिरसठ "
    "चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर "
    "अठहत्तर उन्नासी अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे "
    "इक्यानवे बानवे तिरानवे चौरानवे पंचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे"
).split()
EN_MONTHS = "January February March April May June July August September October November December".split()
HI_MONTHS = "जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर".split()
GROUPS = ((10**7, "crore", "करोड़"), (10**5, "lakh", "लाख"), (1000, "thousand", "हज़ार"), (100, "hundred", "सौ"))


def number(value: int, english: bool) -> str:
    if value < 0:
        return ("minus " if english else "ऋण ") + number(-value, english)
    if value >= 100:
        scale, en, hi = next(group for group in GROUPS if group[0] <= value)
        whole, remainder = divmod(value, scale)
        phrase = f"{number(whole, english)} {en if english else hi}"
        return f"{phrase} {number(remainder, english)}" if remainder else phrase
    if not english:
        return HI_SMALL[value]
    if value < 20:
        return EN_SMALL[value]
    whole, remainder = divmod(value, 10)
    return f"{EN_TENS[whole]} {EN_SMALL[remainder]}" if remainder else EN_TENS[whole]


def amount(paise: int, english: bool) -> str:
    rupees, cents = divmod(abs(paise), 100)
    negative = ("minus " if english else "ऋण ") if paise < 0 else ""
    whole = f"{negative}{number(rupees, english)} {'rupees' if english else 'रुपये'}"
    if cents:
        return whole + f" {'and' if english else 'और'} {number(cents, english)} {'paise' if english else 'पैसे'}"
    return whole


def digits(value: str, english: bool) -> str:
    if not re.fullmatch(r"[0-9]{1,4}", value):
        raise ValueError("Unexpected numeric field")
    return " ".join(number(int(ch), english) for ch in value)


def date_words(value: str, english: bool) -> str:
    day = date.fromisoformat(value)
    month = (EN_MONTHS if english else HI_MONTHS)[day.month - 1]
    return f"{number(day.day, english)} {month} {number(day.year, english)}"


def rate(value: str, english: bool) -> str:
    match = re.fullmatch(r"([0-9]{1,3})(?:\.([0-9]{1,4}))?%", value)
    if match is None:
        raise ValueError("Unexpected rate")
    whole, fraction = match.groups()
    phrase = number(int(whole), english)
    if fraction:
        phrase += f" {'point' if english else 'दशमलव'} {digits(fraction, english)}"
    return f"{phrase} {'percent' if english else 'प्रतिशत'}"


def debit_settings(ending: str, block: str, ecom: int, pos: int, atm: int, english: bool) -> str:
    """Describe recorded switches separately from the overall simulated block."""
    states = {
        "unspecified": ("not specified", "निर्दिष्ट नहीं है"),
        "none": ("none", "कोई ब्लॉक नहीं"),
        "temporary": ("temporary", "अस्थायी"),
        "permanent": ("permanent", "स्थायी"),
    }
    if not isinstance(ending, str) or len(ending) != 4 or block not in states:
        raise ValueError("Invalid debit status")
    switches = (ecom, pos, atm)
    if any(type(value) is not int or value not in (0, 1) for value in switches):
        raise ValueError("Invalid debit setting")
    last = digits(ending, english)
    if english:
        heading = f"Debit card ending {last}. Simulated block status: {states[block][0]}. Recorded settings."
        labels, values = ("Online payments", "P O S", "A T M"), ("disabled", "enabled")
    else:
        heading = f"आपके डेबिट कार्ड के आखिरी अंक हैं, {last}। डेमो में ब्लॉक की स्थिति, {states[block][1]}। कार्ड की सेटिंग सुनिए।"
        labels, values = ("ऑनलाइन भुगतान", "पी ओ एस", "ए टी एम"), ("बंद", "चालू")
    stop = "." if english else "।"
    return heading + " " + " ".join(f"{label} {values[value]}{stop}" for label, value in zip(labels, switches))


def debit_speech(action: DebitAction, ending: str, language: str, verified: bool) -> str | None:
    english = language == "en"
    try:
        last = digits(ending, english) if len(ending) == 4 else None
    except ValueError:
        return None
    if last is None:
        return None
    operation = {
        DebitAction.TEMPORARY_BLOCK: ("temporary block", "अस्थायी ब्लॉक"),
        DebitAction.PERMANENT_BLOCK: ("permanent block", "स्थायी ब्लॉक"),
        DebitAction.ENABLE_ECOM: ("turn on online payments", "ऑनलाइन भुगतान चालू"),
        DebitAction.DISABLE_ECOM: ("turn off online payments", "ऑनलाइन भुगतान बंद"),
        DebitAction.ENABLE_POS: ("turn on payments at card machines", "पी ओ एस चालू"),
        DebitAction.DISABLE_POS: ("turn off payments at card machines", "पी ओ एस बंद"),
        DebitAction.ENABLE_ATM: ("turn on A T M use", "ए टी एम चालू"),
        DebitAction.DISABLE_ATM: ("turn off A T M use", "ए टी एम बंद"),
    }[action][not english]
    if english:
        card = f"Your debit card ends in {last}."
        if action in (DebitAction.TEMPORARY_BLOCK, DebitAction.PERMANENT_BLOCK):
            request = f"You asked for a {operation}."
            outcome = f"A {operation} is now in place."
        else:
            request = f"You asked to {operation}."
            channel, state = {
                DebitAction.ENABLE_ECOM: ("Online payments", "on"),
                DebitAction.DISABLE_ECOM: ("Online payments", "off"),
                DebitAction.ENABLE_POS: ("Payments at card machines", "on"),
                DebitAction.DISABLE_POS: ("Payments at card machines", "off"),
                DebitAction.ENABLE_ATM: ("A T M transactions", "on"),
                DebitAction.DISABLE_ATM: ("A T M transactions", "off"),
            }[action]
            outcome = f"{channel} are now {state}."
        if verified:
            return f"Simulation verified. {card} {outcome}"
        return f"{card} {request} If that is correct, tap Confirm this action."
    card = f"आपके डेबिट कार्ड के आखिरी अंक हैं, {last}।"
    if verified:
        return f"डेमो में बदलाव सत्यापित हो गया है। {card} {operation}।"
    if language == "hinglish":
        return f"{card} आपकी रिक्वेस्ट है, {operation}। सही है तो स्क्रीन पर कन्फर्म करें।"
    return f"{card} आपका अनुरोध है, {operation}। अगर यह सही है, तो स्क्रीन पर पुष्टि करें।"
