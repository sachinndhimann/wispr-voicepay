"""Parser tests, including the build spec's acceptance tests (section 10).

Run: cd backend && python -m pytest tests/test_parser.py -q
"""
from datetime import date

import pytest

from app.services.contact_matcher import match_contact
from app.services.parser import parse_utterance, refresh_task, select_contact
from app.services.parser.text import collapse_numbers, tokenize

TODAY = date(2026, 11, 27)  # a Friday

CONTACTS = [
    {"id": 1, "name": "Rahul Sharma", "aliases": [], "upi_id": "rahul.sharma@okhdfcbank", "category": "other"},
    {"id": 2, "name": "Rahul Verma", "aliases": [], "upi_id": "rahulverma92@paytm", "category": "other"},
    {"id": 3, "name": "Ramesh Sabzi Wala", "aliases": ["sabzi wala", "sabzi wale", "vegetable vendor", "sabziwala"],
     "upi_id": "ramesh.veg@okaxis", "category": "groceries"},
    {"id": 4, "name": "Gopal Doodh Wala", "aliases": ["doodh wala", "doodh wale", "milkman", "dudh wala"],
     "upi_id": "gopal.dairy@oksbi", "category": "dairy"},
    {"id": 5, "name": "Glamour Salon", "aliases": ["salon", "parlour", "nai"], "upi_id": "glamoursalon@icici",
     "category": "personal_care"},
    {"id": 6, "name": "Gurpreet Kaur", "aliases": ["gurpreet", "preet"], "upi_id": "gurpreet.k@okhdfcbank",
     "category": "other"},
    {"id": 7, "name": "Sunita Didi", "aliases": ["sunita", "kaamwali"], "upi_id": "sunita@ybl",
     "category": "household_help"},
    {"id": 8, "name": "Sharma Kirana Store", "aliases": ["kirana"], "upi_id": None, "category": "groceries"},
]


def parse(text, existing=None, **kw):
    return parse_utterance(text, CONTACTS, existing_tasks=existing, today=TODAY, **kw)


def brief(result):
    return [(t["recipient_name"], t["amount"]) for t in result["tasks"]]


# --------------------------------------------------------------------------
# Acceptance 1: three tasks from one Hindi-English instruction
# --------------------------------------------------------------------------

def test_acceptance_three_tasks_from_one_hinglish_sentence():
    r = parse("Aaj sabzi wale ko 350, salon ko 800 aur doodh wale ko 120 rupaye dene hain.")
    assert r["intent"] == "new_tasks"
    assert brief(r) == [("Ramesh Sabzi Wala", 350), ("Glamour Salon", 800), ("Gopal Doodh Wala", 120)]
    assert [t["purpose"] for t in r["tasks"]] == ["Vegetables", "Salon", "Milk"]
    assert [t["category"] for t in r["tasks"]] == ["groceries", "personal_care", "dairy"]
    assert all(t["due_date"] == "2026-11-27" for t in r["tasks"])
    assert all(t["status"] == "READY_TO_PAY" for t in r["tasks"])
    assert r["language"] == "hinglish"
    assert "teen payment" in r["message"] and "₹800" in r["message"]


def test_english_reply_for_english_instruction():
    r = parse("Pay the vegetable vendor 350, salon 800 and the milkman 120 today")
    assert brief(r) == [("Ramesh Sabzi Wala", 350), ("Glamour Salon", 800), ("Gopal Doodh Wala", 120)]
    assert r["message"].startswith("I found 3 payments") or r["message"].startswith("I found three payments")
    assert "₹350 for vegetables, ₹800 for salon and ₹120 for milk" in r["message"]


@pytest.mark.parametrize("text,expected", [
    ("Rahul Sharma ko 500 rupaye aur Gurpreet ko 1200 bhejne hain", [("Rahul Sharma", 500), ("Gurpreet Kaur", 1200)]),
    ("send 250 to Gurpreet and 99 to Sunita", [("Gurpreet Kaur", 250), ("Sunita Didi", 99)]),
    ("Gurpreet ko do sau pachas, Sunita didi ko dedh hazaar", [("Gurpreet Kaur", 250), ("Sunita Didi", 1500)]),
    ("salon ko saade teen sau", [("Glamour Salon", 350)]),
    ("sabzi wale ko ₹1,250/- aur doodh wale ko Rs.60", [("Ramesh Sabzi Wala", 1250), ("Gopal Doodh Wala", 60)]),
    ("pay Gurpreet two thousand five hundred", [("Gurpreet Kaur", 2500)]),
    ("Gurpreet ko 2.5k", [("Gurpreet Kaur", 2500)]),
])
def test_amount_and_recipient_variants(text, expected):
    assert brief(parse(text)) == expected


def test_devanagari_hindi():
    r = parse("आज सब्ज़ी वाले को ३५० और दूध वाले को 120 रुपये देने हैं")
    assert [t["amount"] for t in r["tasks"]] == [350, 120]
    assert [t["purpose"] for t in r["tasks"]] == ["Vegetables", "Milk"]
    assert r["language"] == "hi" and r["locale"] == "hi_deva"
    assert "मैंने दो पेमेंट समझे" in r["message"]


# --------------------------------------------------------------------------
# Acceptance 2: Punjabi-influenced speech / text fallback
# --------------------------------------------------------------------------

def test_acceptance_romanised_punjabi():
    r = parse("Ajj sabji wale nu 350 te doodh wale nu 120 rupaye dene ne")
    assert brief(r) == [("Ramesh Sabzi Wala", 350), ("Gopal Doodh Wala", 120)]
    assert r["language"] == "pa"
    assert r["message"].startswith("Main do payment samjhe")
    assert all(t["due_date"] == "2026-11-27" for t in r["tasks"])


def test_gurmukhi_punjabi():
    r = parse("ਗੁਰਪ੍ਰੀਤ ਨੂੰ ਪੰਜ ਸੌ ਤੇ ਦੁੱਧ ਵਾਲੇ ਨੂੰ ੧੨੦ ਰੁਪਏ ਦੇਣੇ ਨੇ")
    assert [t["amount"] for t in r["tasks"]] == [500, 120]
    assert r["tasks"][1]["purpose"] == "Milk"
    assert r["language"] == "pa" and r["locale"] == "pa_guru"
    assert "ਮੈਂ ਦੋ ਪੇਮੈਂਟ ਸਮਝੇ" in r["message"]


def test_punjabi_typed_fallback_with_date():
    r = parse("Gurpreet nu kall 2000 dene ne, kiraye layi")
    t = r["tasks"][0]
    assert (t["recipient_name"], t["amount"], t["due_date"]) == ("Gurpreet Kaur", 2000, "2026-11-28")
    assert t["purpose"] == "Rent" and t["category"] == "rent"


# --------------------------------------------------------------------------
# Acceptance 3: duplicate contact names resolved only by the user
# --------------------------------------------------------------------------

def test_acceptance_duplicate_names_need_user_choice():
    r = parse("Rahul ko 500 bhejne hain")
    t = r["tasks"][0]
    assert t["contact_id"] is None and t["upi_id"] is None
    assert t["status"] == "NEEDS_RECIPIENT"
    assert {c["name"] for c in t["candidates"]} == {"Rahul Sharma", "Rahul Verma"}
    q = r["clarifications"][0]
    assert q["kind"] == "choose_contact" and "Rahul Sharma aur Rahul Verma" in q["question"]

    picked = select_contact(t, 2, CONTACTS, r["locale"])
    assert picked["task"]["recipient_name"] == "Rahul Verma"
    assert picked["task"]["upi_id"] == "rahulverma92@paytm"
    assert picked["task"]["status"] == "READY_TO_PAY"
    assert picked["message"] == "Theek hai: Rahul Verma ko ₹500."


def test_duplicate_names_resolved_by_voice():
    r = parse("Rahul ko 500 bhejne hain")
    r2 = parse("Rahul Sharma", existing=r["tasks"])
    assert r2["intent"] == "select_contact"
    assert r2["tasks"][0]["contact_id"] == 1
    assert r2["message"] == "Theek hai: Rahul Sharma ko ₹500."


def test_english_disambiguation_message():
    r = parse("Send 500 to Rahul")
    assert r["clarifications"][0]["question"] == (
        "I found two contacts named Rahul: Rahul Sharma and Rahul Verma. Which one do you mean?")


def test_fuzzy_match_is_only_a_suggestion():
    r = parse("Gurprit ko 300")
    t = r["tasks"][0]
    assert t["contact_id"] is None and t["status"] == "NEEDS_RECIPIENT"
    assert t["candidates"][0]["name"] == "Gurpreet Kaur"
    assert r["clarifications"][0]["kind"] == "confirm_contact"


def test_unknown_recipient_still_saved_as_draft():
    r = parse("Pappu ko 200 dene hain")
    t = r["tasks"][0]
    assert (t["recipient_name"], t["amount"], t["status"]) == ("Pappu", 200, "NEEDS_RECIPIENT")
    assert r["clarifications"][0]["kind"] == "info"


def test_surname_shared_by_person_and_shop_is_ambiguous():
    assert match_contact("Sharma ji", CONTACTS).status == "ambiguous"


# --------------------------------------------------------------------------
# Acceptance 4: correct an amount without touching other tasks
# --------------------------------------------------------------------------

@pytest.mark.parametrize("correction", [
    "Actually, make the salon payment 900, not 800.",
    "salon wala 800 nahi 900",
    "salon ka 800 se 900 kar do",
    "sorry, salon 900",
    "ਸੈਲੂਨ ਵਾਲੇ ਨੂੰ 900 ਕਰ ਦਿਓ",
])
def test_acceptance_amount_correction_preserves_other_tasks(correction):
    r = parse("Aaj sabzi wale ko 350, salon ko 800 aur doodh wale ko 120 rupaye dene hain")
    before = {t["draft_id"]: t for t in r["tasks"]}
    salon_id = r["tasks"][1]["draft_id"]
    r2 = parse(correction, existing=r["tasks"])
    assert r2["intent"] == "correction"
    assert r2["changed_task_ids"] == [salon_id]
    after = {t["draft_id"]: t for t in r2["tasks"]}
    assert after[salon_id]["amount"] == 900
    for did, t in before.items():
        if did != salon_id:
            assert after[did] == t
    assert "900" in r2["message"]


def test_correction_by_old_amount_only():
    r = parse("sabzi wale ko 350 aur doodh wale ko 120")
    r2 = parse("not 120, 150", existing=r["tasks"])
    assert brief(r2) == [("Ramesh Sabzi Wala", 350), ("Gopal Doodh Wala", 150)]


def test_correction_remove_task():
    r = parse("sabzi wale ko 350 aur doodh wale ko 120")
    r2 = parse("doodh wala hata do", existing=r["tasks"])
    assert brief(r2) == [("Ramesh Sabzi Wala", 350)]
    assert r2["message"].startswith("Doodh wala payment hata diya") or "hata diya" in r2["message"]


def test_correction_due_date():
    r = parse("sabzi wale ko 350 aur doodh wale ko 120")
    r2 = parse("actually doodh wala parso", existing=r["tasks"])
    assert r2["tasks"][1]["due_date"] == "2026-11-29"
    assert r2["tasks"][0] == r["tasks"][0]


def test_ambiguous_correction_asks_which():
    r = parse("sabzi wale ko 350 aur doodh wale ko 120")
    r2 = parse("actually make it 500", existing=r["tasks"])
    assert r2["changed_task_ids"] == []
    assert r2["clarifications"][0]["kind"] == "which_task"
    assert r2["tasks"] == r["tasks"]


def test_new_task_is_not_mistaken_for_correction():
    r = parse("sabzi wale ko 350")
    r2 = parse("Gurpreet ko 700 dene hain", existing=r["tasks"])
    assert r2["intent"] == "new_tasks"
    assert brief(r2) == [("Ramesh Sabzi Wala", 350), ("Gurpreet Kaur", 700)]


# --------------------------------------------------------------------------
# Acceptance 5: unclear / noisy speech keeps drafts
# --------------------------------------------------------------------------

def test_acceptance_unclear_part_keeps_understood_tasks():
    r = parse("sabzi wale ko 350 aur [inaudible] aur doodh wale ko 120")
    assert brief(r) == [("Ramesh Sabzi Wala", 350), ("Gopal Doodh Wala", 120)]
    assert r["unparsed"]
    assert "samajh nahi aaya" in r["message"]


def test_garbled_followup_preserves_drafts():
    r = parse("sabzi wale ko 350 aur doodh wale ko 120")
    r2 = parse("hmm umm ...", existing=r["tasks"])
    assert r2["tasks"] == r["tasks"]
    assert r2["intent"] == "unclear"
    r3 = parse("", existing=r["tasks"])
    assert r3["tasks"] == r["tasks"] and "2" in r3["message"]


def test_low_stt_confidence_flags_review():
    r = parse("salon ko 800", stt_confidence=0.4)
    assert r["tasks"][0]["needs_review"] is True
    assert "low_confidence" in r["tasks"][0]["issues"]
    assert "Awaaz saaf nahi thi" in r["message"]


def test_missing_amount_asks_targeted_question():
    r = parse("Gurpreet ko bhi dene hain aur salon ko 800")
    assert brief(r) == [("Gurpreet Kaur", None), ("Glamour Salon", 800)]
    assert r["tasks"][0]["status"] == "NEEDS_DETAILS"
    assert any(q["kind"] == "missing_amount" and "Gurpreet" in q["question"] for q in r["clarifications"])


def test_missing_recipient_asks_who():
    r = parse("500 rupaye dene hain")
    t = r["tasks"][0]
    assert (t["recipient_name"], t["amount"], t["status"]) == (None, 500, "NEEDS_RECIPIENT")
    assert r["clarifications"][0]["question"] == "₹500 kisko dene hain?"


# --------------------------------------------------------------------------
# Dates, numbers and guards
# --------------------------------------------------------------------------

@pytest.mark.parametrize("text,due", [
    ("Gurpreet ko kal 500", "2026-11-28"),
    ("pay Gurpreet 500 tomorrow", "2026-11-28"),
    ("Gurpreet ko parso 500", "2026-11-29"),
    ("Gurpreet ko 5 tarikh ko 500", "2026-12-05"),
    ("pay Gurpreet 500 on 30th", "2026-11-30"),
    ("Gurpreet ko somvar ko 500", "2026-11-30"),
    ("Gurpreet ko agle hafte 500", "2026-12-04"),
    ("Gurpreet ko mahine ke end tak 500", "2026-11-30"),
    ("pay Gurpreet 500 on 3 December", "2026-12-03"),
])
def test_due_dates_never_become_amounts(text, due):
    t = parse(text)["tasks"][0]
    assert (t["amount"], t["due_date"]) == (500, due)


def test_counts_and_times_are_not_amounts():
    r = parse("teen payment hain: sabzi wale ko 350, 5 baje salon ko 800")
    assert [t["amount"] for t in r["tasks"]] == [350, 800]


def test_verb_do_is_not_two():
    r = parse("salon ko 800 de do")
    assert brief(r) == [("Glamour Salon", 800)]


def test_shared_amount_with_dono():
    r = parse("Gurpreet aur Sunita dono ko 500")
    assert brief(r) == [("Gurpreet Kaur", 500), ("Sunita Didi", 500)]


def test_bill_payee():
    r = parse("bijli ka bill 1450 aur school ki fees 3000")
    assert [(t["purpose"], t["amount"], t["category"]) for t in r["tasks"]] == [
        ("Electricity", 1450, "utilities"), ("School fees", 3000, "education")]


def test_contact_without_upi_needs_recipient_details():
    t = parse("kirana ko 640")["tasks"][0]
    assert t["contact_id"] == 8 and t["status"] == "NEEDS_RECIPIENT" and "missing_upi" in t["issues"]


def test_over_limit_amount_warns():
    r = parse("Gurpreet ko 2 lakh")
    assert r["tasks"][0]["amount"] == 200000
    assert any(q["kind"] == "check_amount" for q in r["clarifications"])


def test_refresh_after_manual_edit():
    t = parse("Rahool ko 500")["tasks"][0]
    t["recipient_name"] = "Gurpreet"
    out = refresh_task(t, CONTACTS)
    assert out["task"]["contact_id"] == 6 and out["task"]["status"] == "READY_TO_PAY"


@pytest.mark.parametrize("words,value", [
    ("do sau pachas", 250), ("dedh hazaar", 1500), ("dhai sau", 250), ("saade teen sau", 350),
    ("sava do hazaar", 2250), ("paune do sau", 175), ("ek lakh bees hazaar", 120000),
    ("two hundred and fifty", 250), ("twenty five", None), ("पाँच सौ", 500), ("ਪੰਜ ਸੌ", 500),
    ("1,50,000", 150000), ("2 hazaar 500", 2500),
])
def test_number_words(words, value):
    toks = [t for t in collapse_numbers(tokenize(words)) if t.kind == "num"]
    if value is None:
        assert not toks or toks[0].value == 25  # "twenty five" alone reads as 25 only with currency
    else:
        assert len(toks) == 1 and toks[0].value == value


def test_pay_later_request_points_at_contact():
    r = parse("Let's pay the vegetable vendor")
    assert r["intent"] == "pay_request"
    assert r["pay_target"]["contact_id"] == 3
    # a missing amount without "pay now" words is still a new draft
    assert parse("Gurpreet ko bhi dene hain")["intent"] == "new_tasks"
