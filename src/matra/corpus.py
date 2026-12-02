"""Real words that trip text-handling code, one list per script.

Every word carries at least one combining mark (a vowel sign, virama, nukta
or anusvara): the code points that ASCII-minded code treats as "not a letter".
"""

WORDS: dict[str, list[str]] = {
    "Devanagari (Hindi)": ["हिंदी", "किताब", "क्षमा", "प्रेम", "शुक्रिया"],
    "Devanagari (Marathi)": ["मराठी", "महाराष्ट्र"],
    "Bengali": ["বাংলা", "ভালোবাসা", "কলকাতা"],
    "Tamil": ["தமிழ்", "நன்றி", "சென்னை"],
    "Telugu": ["తెలుగు", "హైదరాబాద్"],
    "Kannada": ["ಕನ್ನಡ", "ಬೆಂಗಳೂರು"],
    "Malayalam": ["മലയാളം", "കേരളം"],
    "Gujarati": ["ગુજરાતી", "અમદાવાદ"],
    "Gurmukhi (Punjabi)": ["ਪੰਜਾਬੀ", "ਅੰਮ੍ਰਿਤਸਰ"],
    "Odia": ["ଓଡ଼ିଆ", "ଭୁବନେଶ୍ୱର"],
}

#: Personal names, for checks on validation code.
NAMES: list[str] = ["राकेश", "प्रिया", "সৌরভ", "முருகன்", "శ్రీనివాస్", "ಅನಿಲ್", "ഗീത", "ગીતા", "ਹਰਪ੍ਰੀਤ"]


def all_words() -> list[str]:
    return [w for words in WORDS.values() for w in words] + NAMES
