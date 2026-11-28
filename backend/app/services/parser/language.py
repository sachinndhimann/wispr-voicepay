"""Language detection and short spoken replies in the user's language.

Task language follows the backend enum (en, hi, pa, hinglish). Replies use a
locale that also keeps the user's script: en, hi_latn, hi_deva, pa_latn,
pa_guru. Romanised Hindi is reported as "hinglish"."""
from __future__ import annotations

import re

from . import lexicon as lx
from .text import Token, script_of


def detect_language(text: str, tokens: list[Token]) -> tuple[str, str]:
    """Return (task_language, reply_locale)."""
    script = script_of(text)
    if script == "deva":
        return "hi", "hi_deva"
    if script == "guru":
        return "pa", "pa_guru"
    keys = [t.key for t in tokens if t.kind == "word"]
    pa = sum(k in lx.PUNJABI_CUES for k in keys)
    # "dene ne" / "karne ne" is a strong Punjabi auxiliary
    pa += 2 * sum(1 for a, b in zip(keys, keys[1:]) if b == "ne" and a in {"dene", "karne", "bhejne"})
    hi = sum(k in lx.HINDI_CUES for k in keys)
    en = sum(k in lx.ENGLISH_CUES for k in keys)
    if pa >= 2 or (pa >= 1 and pa >= hi):
        return "pa", "pa_latn"
    if hi >= 1 and hi >= en / 2:
        return "hinglish", "hi_latn"
    if hi >= 1:
        return "hinglish", "en"  # mostly English with a few Hindi words
    return "en", "en"


def locale_for(language: str | None, text: str = "") -> str:
    script = script_of(text) if text else "latn"
    if language == "hi":
        return "hi_deva" if script == "deva" else "hi_latn"
    if language == "pa":
        return "pa_guru" if script == "guru" else "pa_latn"
    if language == "hinglish":
        return "hi_latn"
    return "en"


_NUM_WORDS = {
    "en": ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"],
    "hi_latn": ["shunya", "ek", "do", "teen", "chaar", "paanch", "chhah", "saat", "aath", "nau", "das"],
    "hi_deva": ["शून्य", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ", "दस"],
    "pa_latn": ["sifar", "ik", "do", "tinn", "chaar", "panj", "chhe", "satt", "atth", "nau", "das"],
    "pa_guru": ["ਸਿਫ਼ਰ", "ਇੱਕ", "ਦੋ", "ਤਿੰਨ", "ਚਾਰ", "ਪੰਜ", "ਛੇ", "ਸੱਤ", "ਅੱਠ", "ਨੌਂ", "ਦਸ"],
}


def count_word(n: int, loc: str) -> str:
    words = _NUM_WORDS.get(loc, _NUM_WORDS["en"])
    return words[n] if 0 <= n < len(words) else str(n)


def rupees(amount: float | None) -> str:
    if amount is None:
        return "₹?"
    whole = int(amount)
    s = str(whole)
    if len(s) > 3:  # Indian grouping: 1,50,000
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts + [tail])
    if amount != whole:
        s += f".{round((amount - whole) * 100):02d}"
    return "₹" + s


T = {
    "found": {
        "en": "I found {n} payments: {items}. Should I save these?",
        "hi_latn": "Maine {n} payment samjhe: {items}. Kya inhe save kar doon?",
        "hi_deva": "मैंने {n} पेमेंट समझे: {items}। क्या इन्हें सेव कर दूँ?",
        "pa_latn": "Main {n} payment samjhe: {items}. Ki main ehna nu save kar deyan?",
        "pa_guru": "ਮੈਂ {n} ਪੇਮੈਂਟ ਸਮਝੇ: {items}। ਕੀ ਮੈਂ ਇਹਨਾਂ ਨੂੰ ਸੇਵ ਕਰ ਦਿਆਂ?",
    },
    "found_one": {
        "en": "I found one payment: {items}. Should I save it?",
        "hi_latn": "Maine ek payment samjha: {items}. Kya ise save kar doon?",
        "hi_deva": "मैंने एक पेमेंट समझा: {items}। क्या इसे सेव कर दूँ?",
        "pa_latn": "Main ik payment samjhi: {items}. Ki main ehnu save kar deyan?",
        "pa_guru": "ਮੈਂ ਇੱਕ ਪੇਮੈਂਟ ਸਮਝੀ: {items}। ਕੀ ਮੈਂ ਇਸਨੂੰ ਸੇਵ ਕਰ ਦਿਆਂ?",
    },
    "item": {
        "en": "{amt} for {label}", "hi_latn": "{label} ke liye {amt}", "hi_deva": "{label} के लिए {amt}",
        "pa_latn": "{label} layi {amt}", "pa_guru": "{label} ਲਈ {amt}",
    },
    "item_no_amount": {
        "en": "{label} (amount missing)", "hi_latn": "{label} (amount baaki)",
        "hi_deva": "{label} (रकम बाकी)", "pa_latn": "{label} (rakam baaki)", "pa_guru": "{label} (ਰਕਮ ਬਾਕੀ)",
    },
    "and": {"en": "and", "hi_latn": "aur", "hi_deva": "और", "pa_latn": "te", "pa_guru": "ਤੇ"},
    "ambiguous": {
        "en": "I found {n} contacts named {name}: {options}. Which one do you mean?",
        "hi_latn": "{name} naam ke {n} contact mile: {options}. Aap kiski baat kar rahe hain?",
        "hi_deva": "{name} नाम के {n} कॉन्टैक्ट मिले: {options}। आप किसकी बात कर रहे हैं?",
        "pa_latn": "{name} naam de {n} contact mile: {options}. Tusi kihde di gall kar rahe ho?",
        "pa_guru": "{name} ਨਾਮ ਦੇ {n} ਕਾਂਟੈਕਟ ਮਿਲੇ: {options}। ਤੁਸੀਂ ਕਿਹਦੇ ਦੀ ਗੱਲ ਕਰ ਰਹੇ ਹੋ?",
    },
    "suggest": {
        "en": "I couldn't find {name} exactly. Did you mean {options}?",
        "hi_latn": "{name} theek se nahi mila. Kya aapka matlab {options} hai?",
        "hi_deva": "{name} ठीक से नहीं मिला। क्या आपका मतलब {options} है?",
        "pa_latn": "{name} theek nahi mileya. Ki tuhada matlab {options} hai?",
        "pa_guru": "{name} ਠੀਕ ਨਹੀਂ ਮਿਲਿਆ। ਕੀ ਤੁਹਾਡਾ ਮਤਲਬ {options} ਹੈ?",
    },
    "or": {"en": "or", "hi_latn": "ya", "hi_deva": "या", "pa_latn": "ja", "pa_guru": "ਜਾਂ"},
    "not_found": {
        "en": "{name} isn't in your contacts. I'll keep the payment and you can add their UPI ID later.",
        "hi_latn": "{name} aapke contacts mein nahi hai. Payment save rahega, UPI ID baad mein jod sakte hain.",
        "hi_deva": "{name} आपके कॉन्टैक्ट्स में नहीं है। पेमेंट सेव रहेगा, UPI ID बाद में जोड़ सकते हैं।",
        "pa_latn": "{name} tuhade contacts vich nahi hai. Payment save rahegi, UPI ID baad vich jod sakde ho.",
        "pa_guru": "{name} ਤੁਹਾਡੇ ਕਾਂਟੈਕਟਸ ਵਿੱਚ ਨਹੀਂ ਹੈ। ਪੇਮੈਂਟ ਸੇਵ ਰਹੇਗੀ, UPI ID ਬਾਅਦ ਵਿੱਚ ਜੋੜ ਸਕਦੇ ਹੋ।",
    },
    "missing_amount": {
        "en": "How much should I note for {name}?", "hi_latn": "{name} ko kitne dene hain?",
        "hi_deva": "{name} को कितने देने हैं?", "pa_latn": "{name} nu kinne dene ne?",
        "pa_guru": "{name} ਨੂੰ ਕਿੰਨੇ ਦੇਣੇ ਨੇ?",
    },
    "missing_recipient": {
        "en": "Who is the {amt} for?", "hi_latn": "{amt} kisko dene hain?", "hi_deva": "{amt} किसको देने हैं?",
        "pa_latn": "{amt} kihnu dene ne?", "pa_guru": "{amt} ਕਿਹਨੂੰ ਦੇਣੇ ਨੇ?",
    },
    "unclear_part": {
        "en": "I didn't catch \"{frag}\". Please say it again or type it. I've kept what I understood.",
        "hi_latn": "\"{frag}\" samajh nahi aaya. Dobara boliye ya type kijiye. Jo samjha, woh rakh liya hai.",
        "hi_deva": "\"{frag}\" समझ नहीं आया। दोबारा बोलिए या टाइप कीजिए। जो समझा, वो रख लिया है।",
        "pa_latn": "\"{frag}\" samajh nahi aaya. Dubara bolo ja type karo. Jo samjheya, oh rakh leya hai.",
        "pa_guru": "\"{frag}\" ਸਮਝ ਨਹੀਂ ਆਇਆ। ਦੁਬਾਰਾ ਬੋਲੋ ਜਾਂ ਟਾਈਪ ਕਰੋ। ਜੋ ਸਮਝਿਆ, ਉਹ ਰੱਖ ਲਿਆ ਹੈ।",
    },
    "nothing": {
        "en": "Sorry, I didn't understand that. Please say it again or type it.",
        "hi_latn": "Maaf kijiye, samajh nahi aaya. Dobara boliye ya type kijiye.",
        "hi_deva": "माफ़ कीजिए, समझ नहीं आया। दोबारा बोलिए या टाइप कीजिए।",
        "pa_latn": "Maaf karna, samajh nahi aaya. Dubara bolo ja type karo.",
        "pa_guru": "ਮਾਫ਼ ਕਰਨਾ, ਸਮਝ ਨਹੀਂ ਆਇਆ। ਦੁਬਾਰਾ ਬੋਲੋ ਜਾਂ ਟਾਈਪ ਕਰੋ।",
    },
    "kept": {
        "en": "Your {n} earlier payments are still saved as drafts.",
        "hi_latn": "Aapke pehle wale {n} payment draft mein surakshit hain.",
        "hi_deva": "आपके पहले वाले {n} पेमेंट ड्राफ्ट में सुरक्षित हैं।",
        "pa_latn": "Tuhadiyan pehlan waliyan {n} payment draft vich surakhit ne.",
        "pa_guru": "ਤੁਹਾਡੀਆਂ ਪਹਿਲਾਂ ਵਾਲੀਆਂ {n} ਪੇਮੈਂਟ ਡਰਾਫਟ ਵਿੱਚ ਸੁਰੱਖਿਅਤ ਨੇ।",
    },
    "low_confidence": {
        "en": "The audio wasn't very clear, so please check these carefully.",
        "hi_latn": "Awaaz saaf nahi thi, kripya inhe dhyan se check kar lijiye.",
        "hi_deva": "आवाज़ साफ़ नहीं थी, कृपया इन्हें ध्यान से जाँच लीजिए।",
        "pa_latn": "Awaaz saaf nahi si, kirpa karke ehna nu dhyaan naal check karo.",
        "pa_guru": "ਆਵਾਜ਼ ਸਾਫ਼ ਨਹੀਂ ਸੀ, ਕਿਰਪਾ ਕਰਕੇ ਇਹਨਾਂ ਨੂੰ ਧਿਆਨ ਨਾਲ ਚੈੱਕ ਕਰੋ।",
    },
    "over_limit": {
        "en": "{amt} is above the usual UPI limit of ₹1,00,000. Please double-check it.",
        "hi_latn": "{amt} aam UPI limit ₹1,00,000 se zyada hai. Kripya ek baar check kar lijiye.",
        "hi_deva": "{amt} आम UPI लिमिट ₹1,00,000 से ज़्यादा है। कृपया एक बार जाँच लीजिए।",
        "pa_latn": "{amt} aam UPI limit ₹1,00,000 ton zyada hai. Ik vaar check kar lao.",
        "pa_guru": "{amt} ਆਮ UPI ਲਿਮਿਟ ₹1,00,000 ਤੋਂ ਵੱਧ ਹੈ। ਇੱਕ ਵਾਰ ਚੈੱਕ ਕਰ ਲਓ।",
    },
    "updated_amount": {
        "en": "Done. The {label} payment is now {amt}. Your other payments are unchanged.",
        "hi_latn": "Ho gaya. {label} wala payment ab {amt} hai. Baaki payment waise hi hain.",
        "hi_deva": "हो गया। {label} वाला पेमेंट अब {amt} है। बाकी पेमेंट वैसे ही हैं।",
        "pa_latn": "Ho gaya. {label} wali payment hun {amt} hai. Baaki payment ohi ne.",
        "pa_guru": "ਹੋ ਗਿਆ। {label} ਵਾਲੀ ਪੇਮੈਂਟ ਹੁਣ {amt} ਹੈ। ਬਾਕੀ ਪੇਮੈਂਟ ਉਹੀ ਨੇ।",
    },
    "updated_date": {
        "en": "Done. The {label} payment is now due on {date}. Your other payments are unchanged.",
        "hi_latn": "Ho gaya. {label} wala payment ab {date} ko dena hai. Baaki payment waise hi hain.",
        "hi_deva": "हो गया। {label} वाला पेमेंट अब {date} को देना है। बाकी पेमेंट वैसे ही हैं।",
        "pa_latn": "Ho gaya. {label} wali payment hun {date} nu deni hai. Baaki payment ohi ne.",
        "pa_guru": "ਹੋ ਗਿਆ। {label} ਵਾਲੀ ਪੇਮੈਂਟ ਹੁਣ {date} ਨੂੰ ਦੇਣੀ ਹੈ। ਬਾਕੀ ਪੇਮੈਂਟ ਉਹੀ ਨੇ।",
    },
    "removed": {
        "en": "Removed the {label} payment. Your other payments are unchanged.",
        "hi_latn": "{label} wala payment hata diya. Baaki payment waise hi hain.",
        "hi_deva": "{label} वाला पेमेंट हटा दिया। बाकी पेमेंट वैसे ही हैं।",
        "pa_latn": "{label} wali payment hata ditti. Baaki payment ohi ne.",
        "pa_guru": "{label} ਵਾਲੀ ਪੇਮੈਂਟ ਹਟਾ ਦਿੱਤੀ। ਬਾਕੀ ਪੇਮੈਂਟ ਉਹੀ ਨੇ।",
    },
    "which_task": {
        "en": "Which payment should I change: {options}?",
        "hi_latn": "Kaunsa payment badloon: {options}?",
        "hi_deva": "कौन सा पेमेंट बदलूँ: {options}?",
        "pa_latn": "Kehdi payment badlan: {options}?",
        "pa_guru": "ਕਿਹੜੀ ਪੇਮੈਂਟ ਬਦਲਾਂ: {options}?",
    },
    "what_change": {
        "en": "What should I change in the {label} payment?",
        "hi_latn": "{label} wale payment mein kya badloon?",
        "hi_deva": "{label} वाले पेमेंट में क्या बदलूँ?",
        "pa_latn": "{label} wali payment vich ki badlan?",
        "pa_guru": "{label} ਵਾਲੀ ਪੇਮੈਂਟ ਵਿੱਚ ਕੀ ਬਦਲਾਂ?",
    },
    "picked": {
        "en": "Okay: {amt} to {name}.", "hi_latn": "Theek hai: {name} ko {amt}.",
        "hi_deva": "ठीक है: {name} को {amt}।", "pa_latn": "Theek aa: {name} nu {amt}.",
        "pa_guru": "ਠੀਕ ਹੈ: {name} ਨੂੰ {amt}।",
    },
}


_SENTENCE_START = re.compile(r"(^|[.?!]\s+)([a-z])")


def fragment(key: str, loc: str, **kw) -> str:
    """Like say() but for text placed mid-sentence: no capitalisation."""
    table = T[key]
    return table.get(loc, table["en"]).format(**kw)


def say(key: str, loc: str, **kw) -> str:
    table = T[key]
    out = table.get(loc, table["en"]).format(**kw)
    return _SENTENCE_START.sub(lambda m: m.group(1) + m.group(2).upper(), out)


def join_list(items: list[str], loc: str, word: str = "and") -> str:
    if len(items) <= 1:
        return "".join(items)
    conj = T[word].get(loc, T[word]["en"])
    return ", ".join(items[:-1]) + f" {conj} " + items[-1]
