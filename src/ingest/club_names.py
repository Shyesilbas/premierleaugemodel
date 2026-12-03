"""Club and person name folding shared by every feed that names clubs differently (UEFA, PulseLive, TheStatsAPI files).

'Man Utd' and 'Manchester United', 'FC København' and 'Copenhagen' resolve to the same key, so feeds can be paired
by club name when they share no ids.
"""

from __future__ import annotations

import difflib
import re
import unicodedata

CLUB_ALIASES = {
    "manutd": "manchesterunited", "mancity": "manchestercity", "atleti": "atleticomadrid",
    "paris": "parissaintgermain", "sbratislava": "slovanbratislava", "bayernmunchen": "bayernmunich",
    "spurs": "tottenhamhotspur", "bdortmund": "borussiadortmund",
    "nottmforest": "nottinghamforest", "rennes": "staderennais", "hbeersheva": "hapoelbeersheva",
    "copenhagen": "kobenhavn", "mtelaviv": "maccabitelaviv", "unionsg": "royaleunionsaintgilloise", "inter": "internazionale", "intermilano": "internazionale",
}
CLUB_NOISE = re.compile(r"\b(fc|cf|sk|fk|ac|as|sc|afc|bk|ssc|rb|sl|nk|ks|vfb|vfl|tsg|sv|us|ud|rc|ca|club|gnk|aik|aif|kv|cd)\b")


# Letters Unicode decomposition cannot reduce to ASCII (it only strips combining accents).
_TRANSLITERATION = str.maketrans({"ø": "o", "Ø": "O", "æ": "ae", "Æ": "AE", "œ": "oe", "Œ": "OE", "ß": "ss", "ł": "l", "Ł": "L",
                                  "đ": "d", "Đ": "D", "ð": "d", "Ð": "D", "þ": "th", "Þ": "Th", "ı": "i"})


def fold_text(text: str) -> str:
    """Lower-case ASCII form of a name: 'København' -> 'kobenhavn', 'Ødegaard' -> 'odegaard'."""
    return unicodedata.normalize("NFKD", (text or "").translate(_TRANSLITERATION)).encode("ascii", "ignore").decode().casefold()


def normalize_club(name: str) -> str:
    value = fold_text(name)
    value = re.sub(r"[^a-z0-9]+", "", CLUB_NOISE.sub(" ", value))
    return CLUB_ALIASES.get(value, value)


def club_similarity(a: str, b: str) -> float:
    left, right = normalize_club(a), normalize_club(b)
    if left == right:
        return 1.0
    if min(len(left), len(right)) >= 3 and (left in right or right in left):
        return 0.95
    return difflib.SequenceMatcher(None, left, right).ratio()
