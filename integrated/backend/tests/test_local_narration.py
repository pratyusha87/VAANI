"""TEST_ONLY banking data and local narration security checks."""
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Event

from fastapi.testclient import TestClient
import pytest

from backend.app.bank_narration import amount, date_words, digits, rate
from backend.app.conversation import ConversationEngine
from backend.app.main import app
from backend.app.official import OfficialBank
from backend.import_official import SCHEMA

SECRET = "TEST_ONLY-local-narration-operator"


@pytest.fixture
def local_client(monkeypatch, tmp_path):
    db = tmp_path / "TEST_ONLY.sqlite3"
    with sqlite3.connect(db) as conn:
        conn.executescript(SCHEMA)
        conn.executescript("""
            INSERT INTO profile VALUES ('P999999');
            INSERT INTO product_map VALUES ('TEST_ONLY', 'TEST_ONLY');
            INSERT INTO account VALUES (1, 'P999999', 1, '0042', 'TEST_ONLY', 123456);
            INSERT INTO txn VALUES (1, 1, '2026-04-23', 'Debit', 4050);
            INSERT INTO fd VALUES ('P999999', 234500, '7.05%', '2027-01-06');
            INSERT INTO debit VALUES ('P999999', '0042', 1, 1, 1, 'none', 0);
        """)
    monkeypatch.setattr(app.state, "engine", ConversationEngine(OfficialBank(db), SECRET))
    monkeypatch.setattr(app.state.local_synthesis, "speak", lambda *_: (b"RIFF_TEST_ONLY", 5, 10))
    return TestClient(app, client=("127.0.0.1", 50100))


def start(client, language="en", approve=True):
    call = client.post("/api/calls", json={"language": language}).json()
    headers = {"X-Vaani-Call": call["token"]}
    if approve:
        challenge = client.post("/api/calls/challenge", headers=headers).json()["challenge"]
        response = client.post("/api/approval", json={"challenge": challenge, "secret": SECRET, "profile": "P999999"})
        assert response.status_code == 200
    return headers


def test_narration_keeps_values_and_leading_zeroes():
    assert amount(123456, True) == "one thousand two hundred thirty four rupees and fifty six paise"
    assert amount(4050, False) == "चालीस रुपये और पचास पैसे"
    assert digits("0042", False) == "शून्य शून्य चार दो"
    assert date_words("2026-04-23", False) == "तेईस अप्रैल दो हज़ार छब्बीस"
    assert rate("7.05%", False) == "सात दशमलव शून्य पाँच प्रतिशत"
    with pytest.raises(ValueError):
        digits("000042", True)
    with pytest.raises(ValueError):
        rate("arbitrary bank narrative", False)


def test_authorised_templates_and_session_bound_audio(local_client):
    caller = start(local_client, "hi")
    unauthorized = start(local_client, "hi", approve=False)
    body = {"text": "मेरे बचत खाते का बैलेंस बताइए", "speak": True}
    denied = local_client.post("/api/calls/turn", headers=unauthorized, json=body).json()
    assert denied["speech_id"] and denied["spoken_caption"] == denied["answer"] == (
        "पहले रिक्वेस्ट अप्रूवल दबाएँ। डेमो के लिए ऑपरेटर से मंज़ूरी लें। फिर अपना सवाल दोबारा पूछें।"
    )
    assert not denied["confirmation_id"]
    assert local_client.get("/api/calls/banking/savings", headers=unauthorized).status_code == 403
    result = local_client.post("/api/calls/turn", headers=caller, json=body).json()
    assert "1,234.56" in result["answer"]
    assert "शून्य शून्य चार दो" in result["spoken_caption"]
    assert "TEST_ONLY" not in result["spoken_caption"]
    path = f"/api/calls/local-audio/{result['speech_id']}"
    assert local_client.get(path, headers=unauthorized).status_code == 403
    assert local_client.get(path, headers=start(local_client)).status_code == 404
    remote = TestClient(app, client=("192.0.2.1", 50100))
    assert remote.get(path, headers=caller).status_code == 403
    rendered = local_client.get(path, headers=caller)
    assert rendered.content == b"RIFF_TEST_ONLY" and rendered.headers["Cache-Control"] == "no-store"
    local_client.delete("/api/calls/debit/preview", headers=caller).raise_for_status()
    assert local_client.get(path, headers=caller).status_code == 404


def test_interruption_discards_synthesis_already_in_progress(local_client, monkeypatch):
    caller = start(local_client)
    first = local_client.post("/api/calls/turn", headers=caller, json={"text": "Show me my balance", "speak": True}).json()
    entered, release = Event(), Event()

    def delayed(*args):
        entered.set()
        assert release.wait(5)
        return b"RIFF_TEST_ONLY", 10, 10

    monkeypatch.setattr(app.state.local_synthesis, "speak", delayed)
    with ThreadPoolExecutor(max_workers=1) as executor:
        pending = executor.submit(local_client.get, f"/api/calls/local-audio/{first['speech_id']}", headers=caller)
        try:
            assert entered.wait(5)
            local_client.delete("/api/calls/debit/preview", headers=caller).raise_for_status()
        finally:
            release.set()
        response = pending.result(timeout=5)
    assert response.status_code == 404 and b"RIFF" not in response.content


def test_voice_preview_stale_revision_and_correction_never_commit(local_client):
    caller = start(local_client, "hinglish")
    engine = app.state.engine
    session = engine.get(caller["X-Vaani-Call"])
    baseline = session.turn_revision
    local_client.delete("/api/calls/debit/preview", headers=caller).raise_for_status()
    prompt = {"text": "मेरा debit card permanently block कर दीजिए", "speak": True}
    stale = local_client.post("/api/calls/turn", headers=caller, json={**prompt, "local_revision": baseline})
    assert stale.status_code == 409
    preview = local_client.post("/api/calls/turn", headers=caller, json=prompt).json()
    assert "स्थायी" in preview["spoken_caption"]
    assert engine.banking.read(session.principal, "debit_cards").endswith("none.")
    corrected = local_client.post("/api/calls/turn", headers=caller, json={"text": "actually temporary block कर दीजिए", "speak": True}).json()
    assert "अस्थायी" in corrected["spoken_caption"]
    assert local_client.post("/api/calls/debit/confirm", headers=caller, json={"confirmation_id": preview["confirmation_id"]}).status_code == 409
    verified = local_client.post("/api/calls/debit/confirm", headers=caller, json={
        "confirmation_id": corrected["confirmation_id"], "speak": True,
    }).json()
    assert "सत्यापित" in verified["spoken_caption"]
    assert engine.banking.read(session.principal, "debit_cards").endswith("temporary.")
def test_source_only_kb_narration_without_banking_approval(local_client, monkeypatch):
    engine = app.state.engine
    with engine.banking.connect(write=True) as connection:
        connection.execute("INSERT INTO knowledge VALUES (?, ?, ?)", (
            "A TEST_ONLY paper lantern requires a sample receipt.", "TEST_ONLY handbook", "section one",
        ))
        connection.execute("INSERT INTO knowledge VALUES (?, ?, ?)", (
            "A TEST_ONLY violet lamp uses a table: field | sample.", "TEST_ONLY handbook", "section two",
        ))
    caller = start(local_client, "hi", approve=False)
    result = local_client.post("/api/calls/turn", headers=caller, json={
        "text": "Tell me about paper lantern", "speak": True,
    }).json()
    assert result["spoken_caption"] == "A TEST_ONLY paper lantern requires a sample receipt."
    assert "Source:" in result["answer"] and "Source:" not in result["spoken_caption"]
    path = f"/api/calls/local-audio/{result['speech_id']}"
    spoken = []
    def record(text, language):
        spoken.append((text, language))
        return b"RIFF_TEST_ONLY", 1, 2

    monkeypatch.setattr(app.state.local_synthesis, "speak", record)
    assert local_client.get(path, headers=start(local_client)).status_code == 404
    assert local_client.get(path, headers=caller).status_code == 200
    assert spoken == [(result["spoken_caption"], "en")]
    assert local_client.get("/api/calls/banking/savings", headers=caller).status_code == 403
    table = local_client.post("/api/calls/turn", headers=caller, json={
        "text": "Tell me about violet lamp", "speak": True,
    }).json()
    assert table["speech_id"] is None and "Source:" in table["answer"]


def test_banking_normalisation_preserves_negation_and_requires_exact_action():
    from backend.app.dialogue import Intent, clear_intent, normalise_banking_text

    assert normalise_banking_text("ending शून्य शून्य चार दो") == "ending 0042"
    assert normalise_banking_text("अंतिम अंक ००४२") == "अंतिम अंक 0042"
    assert clear_intent("Mera fixed deposit dikhaie").intent == Intent.READ
    assert clear_intent("Mera debit card temporarily block kar dijiye").intent == Intent.DEBIT_ACTION
    for phrase in ("mera debit card temporary", "mera debit card temporarily block nahi kar dijiye",
                   "मेरा डेबिट कार्ड अस्थायी रूप से ब्लॉक मत करें", "mera debit card sampay rili block kar dijie"):
        assert clear_intent(phrase) is None


def test_misheard_block_and_spoken_choice_only_prepare_after_approval(local_client):
    caller = start(local_client, approve=False)
    engine = app.state.engine
    call = engine.get(caller["X-Vaani-Call"])

    def turn(text):
        response = local_client.post("/api/calls/turn", headers=caller, json={"text": text, "speak": True})
        assert response.status_code == 200
        return response.json()

    unclear = turn("block my depit card")
    assert "Did you mean your debit card?" in unclear["answer"]
    assert unclear["speech_id"] and unclear["spoken_caption"] == unclear["answer"]
    assert unclear["confirmation_id"] is None and call.pending is None
    path = f"/api/calls/local-audio/{unclear['speech_id']}"
    assert local_client.get(path, headers=caller).status_code == 200
    assert local_client.get(path, headers=start(local_client)).status_code == 404
    assert turn("permanent")["confirmation_id"] is None

    choice = turn("debit card block it")
    assert "temporarily or permanently" in choice["answer"]
    assert choice["confirmation_id"] is None and call.pending is None
    denied = turn("temporarily")
    assert "approval" in denied["answer"].lower()
    assert denied["confirmation_id"] is None

    challenge = local_client.post("/api/calls/challenge", headers=caller).json()["challenge"]
    assert local_client.post("/api/approval", json={
        "challenge": challenge, "secret": SECRET, "profile": "P999999",
    }).status_code == 200
    assert turn("permanently")["confirmation_id"] is None
    assert turn("block my debit card")["confirmation_id"] is None
    # Speech onset retires earlier playback, while retaining the immediately
    # preceding clarification so the caller can give a short answer.
    local_client.delete("/api/calls/debit/preview", headers=caller).raise_for_status()
    prepared = turn("temporarily")
    assert prepared["confirmation_id"]
    assert engine.banking.read(call.principal, "debit_cards").endswith("none.")
    confirmed = local_client.post("/api/calls/debit/confirm", headers=caller, json={
        "confirmation_id": prepared["confirmation_id"], "speak": True,
    })
    assert confirmed.status_code == 200
    assert engine.banking.read(call.principal, "debit_cards").endswith("temporary.")


@pytest.mark.parametrize("invalidate", ["expiry", "stop", "cancel", "language", "handoff", "unrelated"])
def test_debit_block_clarification_context_is_retired(local_client, invalidate):
    caller = start(local_client)
    engine = app.state.engine
    call = engine.get(caller["X-Vaani-Call"])

    def turn(text):
        return local_client.post("/api/calls/turn", headers=caller, json={"text": text}).json()

    assert "temporarily or permanently" in turn("block my debit card")["answer"]
    if invalidate == "expiry":
        call.clarification_expires = 0
    elif invalidate == "stop":
        local_client.delete("/api/calls/debit/preview?reset_context=true", headers=caller).raise_for_status()
    elif invalidate == "cancel":
        turn("don't block it")
    elif invalidate == "language":
        local_client.put("/api/calls/language", headers=caller, json={"language": "hi"}).raise_for_status()
    elif invalidate == "handoff":
        local_client.post("/api/calls/handoff", headers=caller).raise_for_status()
    else:
        turn("what is my savings balance")
    assert turn("permanently")["confirmation_id"] is None
    assert call.pending is None
    assert engine.banking.read(call.principal, "debit_cards").endswith("none.")


def test_repeated_misheard_card_request_can_switch_to_online_controls(local_client):
    caller = start(local_client)
    engine = app.state.engine
    call = engine.get(caller["X-Vaani-Call"])

    def turn(text):
        response = local_client.post("/api/calls/turn", headers=caller, json={"text": text, "speak": True})
        response.raise_for_status()
        return response.json()

    for text, expected in [
        ("block my depit card", "Permanent block"),
        ("perment", "Permanent block"),
        ("online", "Disable online payments"),
    ]:
        reply = turn(text)
        assert reply["confirmation_id"] is None and call.pending is None
        assert reply["speech_id"]
        options = {option["label"]: option["request"] for option in reply["clarification_options"]}
        assert expected in options
    # A visible choice is a complete new banking request, not a confirmation.
    preview = turn(options["Disable online payments"])
    assert preview["confirmation_id"] and call.pending.action.value == "disable_ecom"
    before = engine.banking.read(call.principal, "debit_cards")
    assert "ECOM enabled" in before
    result = local_client.post("/api/calls/debit/confirm", headers=caller, json={
        "confirmation_id": preview["confirmation_id"], "speak": True,
    })
    result.raise_for_status()
    after = engine.banking.read(call.principal, "debit_cards")
    assert "ECOM disabled" in after and "POS enabled" in after and "ATM enabled" in after
    assert after.endswith("none.")


def test_online_choice_does_not_carry_across_sessions_or_stop(local_client):
    caller = start(local_client)
    other = start(local_client)
    engine = app.state.engine

    def turn(headers, text):
        return local_client.post("/api/calls/turn", headers=headers, json={"text": text}).json()

    assert turn(caller, "online")["clarification_options"]
    assert turn(other, "disable")["confirmation_id"] is None
    local_client.delete("/api/calls/debit/preview?reset_context=true", headers=caller).raise_for_status()
    assert turn(caller, "disable")["confirmation_id"] is None
    assert engine.get(caller["X-Vaani-Call"]).pending is None
    assert engine.get(other["X-Vaani-Call"]).pending is None


@pytest.mark.parametrize("boundary", ["channel", "expired", "confirmed", "dashboard", "legacy_text"])
def test_duration_correction_never_reuses_unrelated_or_finished_preview(local_client, boundary):
    headers = start(local_client)
    call = app.state.engine.get(headers["X-Vaani-Call"])

    def turn(text):
        response = local_client.post("/api/calls/turn", headers=headers, json={"text": text})
        response.raise_for_status()
        return response.json()

    initial = "disable ATM on my debit card" if boundary == "channel" else "temporarily block my debit card"
    first = turn(initial)["confirmation_id"]
    assert first
    if boundary == "expired":
        call.clarification_expires = call.pending.expires = 0
    elif boundary == "confirmed":
        local_client.post("/api/calls/debit/confirm", headers=headers, json={"confirmation_id": first}).raise_for_status()
    elif boundary == "dashboard":
        local_client.post("/api/calls/debit/prepare", headers=headers, json={
            "card_reference": "default", "action": "disable_ecom",
        }).raise_for_status()
    elif boundary == "legacy_text":
        local_client.post("/api/calls/text", headers=headers, json={"text": "cancel"})
        assert local_client.post("/api/calls/debit/confirm", headers=headers,
                                 json={"confirmation_id": first}).status_code == 409
    assert turn("actually make it permanent")["confirmation_id"] is None
    assert call.pending is None or call.pending.attempted


def test_spoken_repair_after_onset_replaces_only_a_live_block(local_client):
    headers = start(local_client)

    def turn(text):
        local_client.delete("/api/calls/debit/preview", headers=headers).raise_for_status()
        return local_client.post("/api/calls/turn", headers=headers, json={"text": text, "speak": True}).json()

    assert "temporarily or permanently" in turn("I'd like to block my debit card, please.")["answer"]
    old = turn("Permanently, please.")["confirmation_id"]
    assert old
    replacement = turn("Actually, make it temporary.")
    assert replacement["confirmation_id"] and "temporary block" in replacement["spoken_caption"]
    assert local_client.post("/api/calls/debit/confirm", headers=headers, json={"confirmation_id": old}).status_code == 409
    assert turn("No, don't do that.")["confirmation_id"] is None
    assert local_client.post("/api/calls/debit/confirm", headers=headers,
                             json={"confirmation_id": replacement["confirmation_id"]}).status_code == 409


@pytest.mark.parametrize("choice", ["check settings", "check the current settings", "सेटिंग देखें", "settings"])
def test_spoken_settings_choice_is_a_protected_read(local_client, choice):
    for approved in (False, True):
        headers = start(local_client, approve=approved)
        for text in ("block my depit card", "online", choice):
            result = local_client.post("/api/calls/turn", headers=headers, json={"text": text}).json()
            assert not result["confirmation_id"]
        assert ("ECOM enabled" if approved else "approval") in result["answer"]


@pytest.mark.parametrize("language", ["en", "hi", "hinglish"])
def test_spoken_settings_keep_block_distinct_from_channels(local_client, language):
    headers = start(local_client, language)
    with app.state.engine.banking.connect(write=True) as db:
        db.execute("UPDATE debit SET block='unspecified', ecom=0, atm=0")
    body = {"text": "check my debit card settings", "speak": True}
    reply = local_client.post("/api/calls/turn", headers=headers, json=body).json()
    assert reply["speech_id"] and reply["local_display_only"] and not reply["confirmation_id"]
    expected = ("zero zero four two", "not specified", "Online payments disabled", "P O S enabled", "A T M disabled")
    if language != "en":
        expected = ("शून्य शून्य चार दो", "निर्दिष्ट नहीं है", "ऑनलाइन भुगतान बंद", "पी ओ एस चालू", "ए टी एम बंद")
    assert all(term in reply["spoken_caption"] for term in expected)
    with app.state.engine.banking.connect(write=True) as db:
        db.execute("UPDATE debit SET ecom=9")
    invalid = local_client.post("/api/calls/turn", headers=headers, json=body).json()
    assert not invalid["speech_id"] and "0042" not in invalid["answer"]


def test_empty_audio_retires_preview_and_correction_even_without_client_interrupt(local_client, monkeypatch):
    headers = start(local_client)
    first = local_client.post("/api/calls/turn", headers=headers, json={
        "text": "temporarily block my debit card",
    }).json()
    assert first["confirmation_id"]
    monkeypatch.setattr(app.state.local_recognizer, "transcribe", lambda *_: ("", 0))
    local_client.post("/api/calls/local-transcribe", content=b"\0\0",
                      headers={**headers, "Content-Type": "application/octet-stream"}).raise_for_status()
    assert local_client.post("/api/calls/debit/confirm", headers=headers, json={
        "confirmation_id": first["confirmation_id"],
    }).status_code == 409
    assert not local_client.post("/api/calls/turn", headers=headers, json={
        "text": "actually make it permanent",
    }).json()["confirmation_id"]


def test_english_approval_help_is_fixed_and_contains_no_banking_data(local_client):
    caller = start(local_client, approve=False)
    result = local_client.post("/api/calls/turn", headers=caller, json={
        "text": "Please show my savings balance", "speak": True,
    }).json()
    assert result["answer"] == result["spoken_caption"] == (
        "Tap Request approval. Ask the operator to approve your demo session. Then ask me again."
    )
    assert result["speech_id"] and not result["confirmation_id"]
    assert local_client.get("/api/calls/banking/savings", headers=caller).status_code == 403
    assert not app.state.engine.get(caller["X-Vaani-Call"]).authenticated_until


def test_plain_english_readback_preserves_typed_values_and_direction(local_client):
    caller = start(local_client)

    def spoken(text):
        return local_client.post("/api/calls/turn", headers=caller, json={
            "text": text, "speak": True,
        }).json()["spoken_caption"]

    assert spoken("My savings balance") == (
        "Your account ends in zero zero four two. "
        "Your balance is one thousand two hundred thirty four rupees and fifty six paise."
    )
    assert "seven point zero five percent" in spoken("My fixed deposits")
    assert "forty rupees and fifty paise went out" in spoken("Show recent transactions")
    with app.state.engine.banking.connect(write=True) as db:
        db.execute("UPDATE txn SET direction='Credit'")
    assert "forty rupees and fifty paise came in" in spoken("Show recent transactions")


@pytest.mark.parametrize("language", ["hi", "hinglish"])
def test_plain_hindi_and_hinglish_keep_values_and_protect_private_audio(local_client, language):
    caller = start(local_client, language, approve=False)
    other = start(local_client, language, approve=False)

    def request(headers, text):
        return local_client.post("/api/calls/turn", headers=headers, json={"text": text, "speak": True}).json()

    denial = request(caller, "My balance")
    assert "रिक्वेस्ट अप्रूवल" in denial["spoken_caption"] and "डेमो" in denial["spoken_caption"]
    assert "शून्य" not in denial["spoken_caption"] and not denial["confirmation_id"]
    path = "/api/calls/local-audio/" + denial["speech_id"]
    assert local_client.get(path, headers=caller).status_code == 200
    assert local_client.get(path, headers=other).status_code == 403
    assert local_client.get("/api/calls/banking/savings", headers=caller).status_code == 403
    approved = start(local_client, language)
    balance = request(approved, "My balance")["spoken_caption"]
    assert ("खाते" if language == "hi" else "अकाउंट") in balance
    assert "शून्य शून्य चार दो" in balance and "एक हज़ार दो सौ चौंतीस रुपये और छप्पन पैसे" in balance
    fd = request(approved, "My fixed deposits")["spoken_caption"]
    assert ("ब्याज की दर" if language == "hi" else "इंटरेस्ट रेट") in fd
    assert "सात दशमलव शून्य पाँच प्रतिशत" in fd and "छह जनवरी दो हज़ार सत्ताईस" in fd
    txn = request(approved, "Show transactions")["spoken_caption"]
    assert ("कटे" if language == "hi" else "डेबिट हुए") in txn
    assert "चालीस रुपये और पचास पैसे" in txn and "तेईस अप्रैल दो हज़ार छब्बीस" in txn
    assert not request(approved, "ऑनलाइन पेमेंट")["confirmation_id"]
    assert not request(approved, "बंद मत करो")["confirmation_id"]
