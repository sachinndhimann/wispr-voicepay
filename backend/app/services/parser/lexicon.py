"""Word lists for the rule-based parser: payees/purposes, grammar markers,
dates and language cues. Every list is folded once at import."""
from __future__ import annotations

from dataclasses import dataclass

from .text import fold, fold_set


@dataclass(frozen=True)
class Concept:
    key: str
    category: str           # matches the backend category enum
    labels: dict[str, str]  # reply locale -> label used in spoken replies
    words: frozenset[str]


def _c(key, category, labels, words):
    en, hi, hid, pa, pag = labels
    return Concept(key, category,
                   {"en": en, "hi_latn": hi, "hi_deva": hid, "pa_latn": pa, "pa_guru": pag},
                   fold_set(words))


CONCEPTS: list[Concept] = [
    _c("vegetables", "groceries", ("vegetables", "sabzi", "सब्ज़ी", "sabzi", "ਸਬਜ਼ੀ"),
       ["sabzi", "sabji", "subzi", "subji", "sabzee", "sabziwala", "sabjiwala", "sabziwale",
        "vegetable", "vegetables", "veggie", "veggies", "सब्जी", "सब्ज़ी", "ਸਬਜ਼ੀ", "ਸਬਜੀ"]),
    _c("fruits", "groceries", ("fruits", "phal", "फल", "phal", "ਫਲ"),
       ["phal", "fal", "fruit", "fruits", "fruitwala", "फल", "ਫਲ"]),
    _c("milk", "dairy", ("milk", "doodh", "दूध", "dudh", "ਦੁੱਧ"),
       ["doodh", "dudh", "dood", "doodhwala", "dudhwala", "milk", "milkman", "dairy",
        "दूध", "ਦੁੱਧ", "ਦੁਧ"]),
    _c("salon", "personal_care", ("salon", "salon", "सैलून", "salon", "ਸੈਲੂਨ"),
       ["salon", "saloon", "parlour", "parlor", "barber", "nai", "naai", "haircut",
        "सैलून", "पार्लर", "नाई", "ਸੈਲੂਨ", "ਨਾਈ"]),
    _c("groceries", "groceries", ("groceries", "kirana", "किराना", "kariana", "ਕਰਿਆਨਾ"),
       ["kirana", "kiryana", "kariana", "grocery", "groceries", "ration", "kirane",
        "किराना", "ਕਰਿਆਨਾ"]),
    _c("electricity", "utilities", ("electricity", "bijli", "बिजली", "bijli", "ਬਿਜਲੀ"),
       ["bijli", "electricity", "bijlee", "बिजली", "ਬਿਜਲੀ"]),
    _c("water", "utilities", ("water", "paani", "पानी", "paani", "ਪਾਣੀ"),
       ["paani", "pani", "water", "पानी", "ਪਾਣੀ"]),
    _c("gas", "utilities", ("gas", "gas", "गैस", "gas", "ਗੈਸ"),
       ["gas", "cylinder", "silinder", "lpg", "गैस", "सिलेंडर", "ਗੈਸ", "ਸਿਲੰਡਰ"]),
    _c("recharge", "utilities", ("recharge", "recharge", "रिचार्ज", "recharge", "ਰੀਚਾਰਜ"),
       ["recharge", "wifi", "internet", "broadband", "dth", "रिचार्ज", "ਰੀਚਾਰਜ"]),
    _c("rent", "rent", ("rent", "kiraya", "किराया", "kiraya", "ਕਿਰਾਇਆ"),
       ["kiraya", "kiraaya", "kiraye", "rent", "किराया", "किराए", "ਕਿਰਾਇਆ", "ਕਿਰਾਏ"]),
    _c("laundry", "household_help", ("laundry", "dhobi", "धोबी", "dhobi", "ਧੋਬੀ"),
       ["dhobi", "istri", "laundry", "ironing", "धोबी", "इस्त्री", "ਧੋਬੀ"]),
    _c("house_help", "household_help", ("house help", "kaamwali", "कामवाली", "kamwali", "ਕੰਮ ਵਾਲੀ"),
       ["maid", "bai", "kaamwali", "kamwali", "naukrani", "cook", "helper", "कामवाली", "बाई"]),
    _c("transport", "transport", ("transport", "auto", "ऑटो", "auto", "ਆਟੋ"),
       ["driver", "auto", "rickshaw", "riksha", "taxi", "cab", "petrol", "diesel",
        "ऑटो", "रिक्शा", "ਆਟੋ", "ਰਿਕਸ਼ਾ"]),
    _c("newspaper", "other", ("newspaper", "akhbaar", "अखबार", "akhbaar", "ਅਖਬਾਰ"),
       ["akhbaar", "akhbar", "newspaper", "paperwala", "अखबार", "ਅਖਬਾਰ"]),
    _c("education", "education", ("school fees", "fees", "फीस", "fees", "ਫੀਸ"),
       ["school", "fees", "fee", "tuition", "tution", "coaching", "स्कूल", "फीस", "ट्यूशन",
        "ਸਕੂਲ", "ਫੀਸ", "ਟਿਊਸ਼ਨ"]),
    _c("medicine", "health", ("medicine", "dawai", "दवाई", "dawai", "ਦਵਾਈ"),
       ["dawai", "dawa", "dawaai", "davai", "medicine", "medicines", "chemist", "medical",
        "doctor", "hospital", "दवाई", "दवा", "ਦਵਾਈ", "ਦਵਾ"]),
]

_WORD_TO_CONCEPT = {w: c for c in CONCEPTS for w in c.words}
CONCEPT_BY_KEY = {c.key: c for c in CONCEPTS}


def concept_for(keys: list[str]) -> Concept | None:
    for k in keys:
        if k in _WORD_TO_CONCEPT:
            return _WORD_TO_CONCEPT[k]
    return None


# "sabzi wale", "doodh vala", "सब्ज़ी वाले", "ਸਬਜ਼ੀ ਵਾਲੇ"
WALA = fold_set(["wala", "wale", "wali", "waala", "waale", "waali", "vala", "vale", "vali",
                 "vaala", "vaale", "walla", "wallah", "वाला", "वाले", "वाली", "ਵਾਲਾ", "ਵਾਲੇ", "ਵਾਲੀ"])

HONORIFICS = fold_set(["ji", "jee", "bhai", "bhaiya", "bhaiyya", "bhaisahab", "sir", "madam",
                       "didi", "aunty", "auntie", "uncle", "paaji", "paji", "veerji", "veer",
                       "sahab", "saab", "mr", "mrs", "ms", "जी", "भाई", "भैया", "दीदी", "ਜੀ",
                       "ਪਾਜੀ", "ਵੀਰ"])

# Postpositions that mark the receiver: "Rahul ko", "Gurpreet nu", "राहुल को", "ਗੁਰਪ੍ਰੀਤ ਨੂੰ"
RECIPIENT_MARKERS = fold_set(["ko", "ku", "kon", "nu", "noo", "nun", "nuu", "को", "ਨੂੰ", "ਨੂ", "ਕੋ"])
# English verbs/preposition followed by the receiver
EN_RECIPIENT_LEAD = fold_set(["pay", "send", "give", "transfer", "paying", "sending", "to"])
# Purpose markers: "for rent", "rent ke liye", "kiraye layi"
PURPOSE_AFTER = fold_set(["for"])
PURPOSE_BEFORE = fold_set(["liye", "lie", "liya", "layi", "lai", "vaaste", "vaste", "waste",
                           "waaste", "लिए", "ਲਈ", "ਵਾਸਤੇ"])
POSSESSIVE = fold_set(["ka", "ki", "ke", "da", "di", "de", "का", "की", "के", "ਦਾ", "ਦੀ", "ਦੇ"])
BILL_WORDS = fold_set(["bill", "fees", "fee", "payment", "recharge", "kiraya", "बिल", "ਬਿੱਲ"])

# Utterance splitters between payment items
CONJUNCTIONS = fold_set(["aur", "and", "te", "ate", "tatha", "phir", "fir", "then", "plus",
                         "also", "और", "एवं", "तथा", "फिर", "ਤੇ", "ਅਤੇ", "ਫਿਰ"])

# Words that never form part of a recipient name
FILLERS = fold_set([
    # verbs / auxiliaries
    "dene", "dena", "deni", "de", "dedo", "dijiye", "dijie", "dena", "dene", "bhejne", "bhejna",
    "bhej", "bhejo", "bhejdo", "bhejiye", "karna", "karne", "kar", "karo", "kardo", "karde",
    "karni", "chukana", "chukane", "lautane", "lotane", "hain", "hai", "he", "hai", "ho", "hoga",
    "honge", "tha", "the", "thi", "hai", "haige", "hega", "aa", "ne", "si", "deyo", "dio", "deo",
    "dena", "dene", "payment", "payments", "pay", "send", "give", "transfer", "paying",
    "need", "needs", "have", "has", "want", "wants", "must", "should", "will", "would", "please",
    "pls", "plz", "kindly", "let", "lets", "let's", "us", "is", "are", "was", "be", "make", "do",
    "to", "of", "on", "by",
    # pronouns / particles
    "i", "we", "me", "my", "our", "the", "a", "an", "mujhe", "maine", "main", "mai", "mera",
    "meri", "mere", "hume", "humein", "hamein", "humko", "mainu", "menu", "mainnu", "assi",
    "asi", "tusi", "aap", "bhi", "vi", "sirf", "bas", "toh", "to", "na", "ji", "haan", "ok",
    "okay", "accha", "acha", "theek", "thik", "umm", "um", "uh", "hmm", "so", "just",
    "paise", "paisa", "pese", "paisay", "amount", "total", "baaki", "baki", "udhaar", "udhar",
    "abhi", "jaldi", "zaroor", "wapas", "vapas", "return", "back",
    # Devanagari / Gurmukhi
    "देने", "देना", "है", "हैं", "भेजने", "भेजना", "करना", "मुझे", "पैसे", "भी", "आज",
    "ਦੇਣੇ", "ਦੇਣਾ", "ਨੇ", "ਹੈ", "ਹਨ", "ਭੇਜਣੇ", "ਮੈਨੂੰ", "ਪੈਸੇ", "ਵੀ", "ਕਰਨੇ",
]) | RECIPIENT_MARKERS | POSSESSIVE | PURPOSE_BEFORE | PURPOSE_AFTER | CONJUNCTIONS

# --------------------------------------------------------------------------
# Dates
# --------------------------------------------------------------------------
DAY_OFFSET_WORDS = {
    **{k: 0 for k in fold_set(["aaj", "aj", "ajj", "today", "tonight", "आज", "ਅੱਜ", "ਅਜ"])},
    **{k: 1 for k in fold_set(["kal", "kall", "tomorrow", "कल", "ਕੱਲ", "ਕਲ"])},
    **{k: 2 for k in fold_set(["parso", "parson", "parsoon", "परसों", "परसो", "ਪਰਸੋਂ", "ਪਰਸੋ"])},
}
NEXT_WORDS = fold_set(["next", "agle", "agla", "agli", "aglay", "agale", "agley", "अगले", "ਅਗਲੇ"])
WEEK_WORDS = fold_set(["week", "hafte", "hafta", "hafte", "हफ्ते", "ਹਫ਼ਤੇ", "ਹਫਤੇ"])
MONTH_WORDS = fold_set(["month", "mahine", "mahina", "mahinay", "महीने", "ਮਹੀਨੇ"])
END_WORDS = fold_set(["end", "aakhir", "akhir", "aakhri", "last", "ant", "अंत", "आखिर", "ਅਖੀਰ"])
DATE_SUFFIX = fold_set(["tarikh", "tareekh", "taarikh", "tarik", "tareek", "date", "तारीख",
                        "तारीख़", "ਤਾਰੀਖ", "ਤਰੀਕ", "tareek"])
TIME_SUFFIX = fold_set(["baje", "bje", "vaje", "wajje", "am", "pm", "oclock", "o'clock", "बजे", "ਵਜੇ"])
COUNT_SUFFIX = fold_set(["din", "days", "day", "hafte", "weeks", "mahine", "months", "saal",
                         "years", "log", "logo", "logon", "people", "payments", "payment",
                         "contacts", "baar", "times", "minute", "minutes", "ghante", "hours",
                         "kilo", "kg", "litre", "liter", "packet", "dozen", "दिन", "लोग", "ਦਿਨ"])

WEEKDAYS = {
    **{k: 0 for k in fold_set(["monday", "somvar", "somwar", "somvaar", "सोमवार", "ਸੋਮਵਾਰ"])},
    **{k: 1 for k in fold_set(["tuesday", "mangalvar", "mangalwar", "mangal", "mangalvaar", "मंगलवार", "ਮੰਗਲਵਾਰ"])},
    **{k: 2 for k in fold_set(["wednesday", "budhvar", "budhwar", "budh", "budhvaar", "बुधवार", "ਬੁੱਧਵਾਰ"])},
    **{k: 3 for k in fold_set(["thursday", "guruvar", "guruwar", "veervar", "veervaar", "brihaspativar", "गुरुवार", "ਵੀਰਵਾਰ"])},
    **{k: 4 for k in fold_set(["friday", "shukravar", "shukrawar", "shukarvaar", "jumma", "शुक्रवार", "ਸ਼ੁੱਕਰਵਾਰ"])},
    **{k: 5 for k in fold_set(["saturday", "shanivar", "shaniwar", "shanivaar", "sanichar", "शनिवार", "ਸ਼ਨੀਵਾਰ"])},
    **{k: 6 for k in fold_set(["sunday", "ravivar", "raviwar", "itvaar", "itwar", "aitvaar", "etwaar", "रविवार", "ਐਤਵਾਰ"])},
}
MONTHS = {
    **{fold(m): i for i, names in enumerate([
        ["january", "jan", "जनवरी"], ["february", "feb", "फरवरी"], ["march", "mar", "मार्च"],
        ["april", "apr", "अप्रैल"], ["may", "मई"], ["june", "jun", "जून"], ["july", "jul", "जुलाई"],
        ["august", "aug", "अगस्त"], ["september", "sep", "sept", "सितंबर"],
        ["october", "oct", "अक्टूबर"], ["november", "nov", "नवंबर"], ["december", "dec", "दिसंबर"],
    ], start=1) for m in names},
}

# --------------------------------------------------------------------------
# Corrections
# --------------------------------------------------------------------------
CORRECTION_MARKERS = fold_set([
    "actually", "change", "changed", "make", "instead", "wrong", "correct", "correction",
    "update", "sorry", "rather", "galat", "galti", "badal", "badlo", "badlna", "badalna",
    "badal", "badli", "kar", "karo", "kardo", "nahi", "nahin", "nhi", "not", "matlab",
    "बदल", "बदलो", "गलत", "नहीं", "ਬਦਲ", "ਬਦਲੋ", "ਗਲਤ", "ਨਹੀਂ", "ਨਹੀ",
])
STRONG_CORRECTION = fold_set([
    "actually", "change", "instead", "wrong", "correct", "update", "sorry", "rather", "galat",
    "galti", "badal", "badlo", "badalna", "badli", "बदल", "बदलो", "गलत", "ਬਦਲ", "ਬਦਲੋ", "ਗਲਤ",
])
NEGATION = fold_set(["not", "no", "nahi", "nahin", "nhi", "na", "nai", "नहीं", "ਨਹੀਂ", "ਨਹੀ"])
FROM_WORDS = fold_set(["se", "from", "instead", "ton", "तों", "से", "ਤੋਂ"])
REMOVE_WORDS = fold_set(["cancel", "remove", "delete", "hata", "hatao", "hatado", "hata",
                         "nikal", "nikalo", "rehne", "chhodo", "chhod", "mat", "drop",
                         "हटा", "हटाओ", "रद्द", "ਹਟਾ", "ਹਟਾਓ", "ਰੱਦ"])

# --------------------------------------------------------------------------
# Language cues (romanised text). Devanagari -> hi, Gurmukhi -> pa directly.
# --------------------------------------------------------------------------
PUNJABI_CUES = fold_set(["nu", "noo", "nun", "ajj", "kall", "tusi", "tuhanu", "mainu", "menu",
                         "ate", "tinn", "ikk", "deyo", "dio", "kinne", "vich", "naal", "haige",
                         "hega", "ohnu", "ehnu", "kihnu", "kehde", "paaji", "veerji", "sanu",
                         "assi", "layi", "lai", "dene ne", "karne ne", "si", "jaana", "aa"])
HINDI_CUES = fold_set(["ko", "hai", "hain", "dene", "dena", "bhejne", "bhejna", "aur", "rupaye",
                       "liye", "mujhe", "kal", "aaj", "wale", "wala", "kitne", "karna", "karo",
                       "nahi", "sau", "hazaar", "se", "ka", "ki", "ke", "kar", "do", "parso",
                       "bhi", "humein", "kiraya", "doodh", "sabzi"])
ENGLISH_CUES = fold_set(["pay", "send", "to", "for", "the", "and", "please", "rupees", "today",
                         "tomorrow", "bill", "need", "make", "actually", "give", "vegetable",
                         "milk", "rent", "i", "my", "of", "is", "it", "not", "change", "next",
                         "week", "let's", "lets", "vendor", "payment", "transfer", "hundred",
                         "thousand"])
