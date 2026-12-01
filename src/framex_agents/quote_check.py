"""Does the quote state the fact? Measurements for the DreamRAG rules (Hackathon 3 fix, 1 December 2026).

memory.remember checks one thing: the quote occurs word for word in the message. That proves the words, not the
fact. A quote "s" carried lives_in = paris, "I can" (cut out of "I can't stand olives") carried likes = olives, and
questions, negations and plans passed as statements (docs/risks.md W1 to W3). This module measures what the rules
in policies/dreamrag.fx need to decide whether the quote states the proposed fact:

  wholeWords    the quote starts and ends at word boundaries ("I can" cut out of "I can't" does not)
  valueInQuote  every word of the value occurs in the quote, ignoring case, accents and simple endings (Zürich,
                zurich and zuerich match; dr_keller matches "Dr. Keller"). A value with a digit, such as a birthday
                10-14, a year or an age, is written differently from the quote and is not measured.
  question      the sentence of the quote asks instead of stating ("Is it true that Bob lives in Basel?")
  negated       the clause holding the value negates it (not, n't, never, no longer, nicht, kein ...)
  hedged        the clause holding the value hedges it, or makes it a plan or a condition (maybe, might, I think,
                I'll, going to move, if ..., vielleicht ...)

Python only measures and states facts; the rules decide. A measurement that is None is not stated, and a fact that
is not stated blocks nothing, so whatever this module cannot measure behaves as before. Plain word lists, no model:
the cues find words, not meaning (docs/improvement-quote-check.md lists what they miss).
"""
import re
import unicodedata

VERSION = "dreamrag-quote-check-1"
FLAGS = ("wholeWords", "valueInQuote", "question", "negated", "hedged")

_GERMAN = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"})
_STOP = {"the", "a", "an", "of", "in", "at", "to", "on", "for", "and", "der", "die", "das", "den", "dem", "des",
         "ein", "eine", "einen", "im", "am", "zu", "von", "und"}
_SUFFIXES = ("ing", "ers", "ed", "es", "er", "en", "s", "e")
_FIRST_PERSON = {"i", "me", "my", "mine", "myself", "ich", "mich", "mir", "mein", "meine", "meiner", "meinen", "meinem"}
_ABBREVIATIONS = {"dr", "mr", "mrs", "ms", "prof", "st", "nr", "vs", "etc", "ca", "bzw", "usw", "jr", "sr", "inc", "ltd"}

_CLAUSE = re.compile(r"[,;:–—]|\s(?:but|and|or|while|whereas|although|though|aber|und|oder|sondern|während|obwohl|doch)\s",
                     re.IGNORECASE)
_NEGATION = re.compile(r"\b(?:not|never|nothing|nobody|no one|neither|nor|cannot|no longer|no more|anymore|any more|"
                       r"nicht|nie|niemals|nichts|niemand|kein\w*)\b|n['’]t\b", re.IGNORECASE)
_HEDGE = re.compile(r"\b(?:might|maybe|perhaps|possibly|probably|presumably|supposedly|apparently|someday|one day|"
                    r"i think|i guess|i suppose|i believe|i assume|i suspect|i doubt|i wonder|not sure|unsure|wish|"
                    r"plan(?:s|ned|ning)? to|planning (?:a|an|on)|want(?:s|ed)? to|would like to|hope(?:s|d)? to|gonna|"
                    r"going to (?:move|live|work|stay|start|quit|leave|become|be|marry|change|switch|buy|get|have)|"
                    r"vielleicht|wahrscheinlich|eventuell|möglicherweise|vermutlich|angeblich|irgendwann|"
                    r"ich glaube|glaube ich|ich denke|denke ich|ich vermute|ich nehme an|plane|würde|würden|könnte|"
                    r"könnten)\b|\b(?:would|could|should)\b(?!\s+you\b)|['’]ll\b", re.IGNORECASE)
_WILL = re.compile(r"\bwill\b")  # lower case only: "Will" may be a name
_CONDITION = re.compile(r"^\W*(?:if|unless|whether|in case|falls|sofern)\b", re.IGNORECASE)
_TELLING = re.compile(r"\b(?:want(?:s|ed)?|would like|plan(?:s|ned|ning)?|hope(?:s|d)?) (?:you )?to "
                      r"(?:tell|say|let you know|remember|note|mention|inform|share|add)\b", re.IGNORECASE)
_REMEMBER = re.compile(r"\b(?:remember|note|keep in mind|write down|save|store|merk\w*|notier\w*|speicher\w*)\b",
                       re.IGNORECASE)
_PRONOUN = re.compile(r"^\W*(?:i|i['’]m|me|my|we|we['’]re|our|ich|mein\w*|wir)\W*$", re.IGNORECASE)
_INTERROGATIVE = re.compile(r"^\W*(?:is|are|am|was|were|do|does|did|can|could|will|would|should|shall|has|have|had|"
                            r"isn't|aren't|doesn't|don't|didn't|who|what|where|when|why|how|which|whose|ist|sind|war|"
                            r"waren|hat|haben|kann|kannst|können|wird|wo|was|wer|wann|warum|wieso|weshalb|wie|welche|"
                            r"welcher|welches|stimmt)\b", re.IGNORECASE)


def _fold(text, german=False):
    """Lower case ASCII: Zürich gives zurich, or zuerich with German transliteration."""
    if german:
        text = text.translate(_GERMAN)
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def _words(text, german=False):
    return re.findall(r"[a-z0-9]+", _fold(text, german))


def _stem(word):
    """A crude stem, the same on both sides: olives and olive, hiking and hike, dogs and dog."""
    for suffix in _SUFFIXES:
        if len(word) >= 4 and word.endswith(suffix) and len(word) - len(suffix) >= 3:
            word = word[:-len(suffix)]
            break
    return word[:-1] if word.endswith("e") and len(word) > 3 else word


def _word_found(word, quote_words, identifier):
    stems = {_stem(w) for w in quote_words}
    if _stem(word) in stems:
        return True
    if any("".join(quote_words[i:i + n]) == word for n in (2, 3) for i in range(len(quote_words) - n + 1)):
        return True  # stgallen for "St. Gallen"
    if identifier:  # a short identifier names a thing: acme_lab for "ACME Laboratory", qds for "Quantum Data Science"
        if len(word) >= 2 and any(w.startswith(word) or _abbreviates(word, w) for w in quote_words):
            return True
        return any("".join(w[0] for w in quote_words[i:i + n]) == word
                   for n in range(2, 6) for i in range(len(quote_words) - n + 1))
    return False


def _abbreviates(short, word):
    """bsp for beispielstadt: same first letter, and the letters of short occur in word in order."""
    if short[0] != word[0]:
        return False
    rest = iter(word[1:])
    return all(letter in rest for letter in short[1:])


def _value_words(value, german):
    words = _words(value, german)
    return [w for w in words if w not in _STOP] or words


def value_in_quote(value, quote, *, identifier=False):
    """True when every word of the value occurs in the quote; None when the value is not measured (it holds a
    digit, so it is written differently from the quote, or it has no words at all). A note in brackets, such as who
    made an assessment ("braucht Therapie (laut Ärztin)"), is not part of what the quote must hold."""
    value = re.sub(r"\([^)]*\)", " ", value)
    if any(c.isdigit() for c in value) or not _words(value):
        return None
    if identifier and value.strip().lower() == "me":  # the owner, named by first-person words
        return any(w in _FIRST_PERSON for w in _words(quote))
    for german_value in (False, True):
        words = _value_words(value, german_value)
        for german_quote in (False, True):
            quote_words = _words(quote, german_quote)
            if all(_word_found(w, quote_words, identifier) for w in words):
                return True
    return False


def _is_word(char):
    return char.isalnum() or char == "_"


def whole_words_at(text, start, end):
    """Does text[start:end] start and end at word boundaries? An apostrophe joins a word (can't, don't)."""
    before = text[start - 1] if start > 0 else ""
    after = text[end:end + 2]
    cut_before = bool(before) and _is_word(text[start]) and (_is_word(before) or before in "'’")
    cut_after = bool(after) and _is_word(text[end - 1]) and (_is_word(after[0]) or after in ("'t", "’t"))
    return not cut_before and not cut_after


def _span(text, quote):
    """(start, end, whole words) of the quote: its first occurrence with whole words, else its first occurrence."""
    first, start = None, text.find(quote)
    while start >= 0:
        if whole_words_at(text, start, start + len(quote)):
            return start, start + len(quote), True
        first = first or (start, start + len(quote), False)
        start = text.find(quote, start + 1)
    return first


def _sentence_ends(text):
    """Offsets just after each sentence end: ! ? a line break, or a full stop that does not belong to a number, an
    abbreviation (Dr., St.) or an initial."""
    ends = []
    for match in re.finditer(r"[.!?]+|\n", text):
        if match.group() != "\n" and set(match.group()) == {"."}:
            following = text[match.end():match.end() + 1]
            if following and not following.isspace() and following not in "\"'”’»)":
                continue  # 3.5, notes.txt, e.g.
            word = re.search(r"(\w+)$", text[:match.start()])
            if word and (len(word.group(1)) == 1 or word.group(1).lower() in _ABBREVIATIONS):
                continue
        ends.append(match.end())
    return ends


def _clauses(text, start, end):
    """[(start, end)] of the clauses of text[start:end], split at commas, colons, semicolons, dashes and conjunctions."""
    spans, last = [], start
    for match in _CLAUSE.finditer(text, start, end):
        spans.append((last, match.start()))
        last = match.end()
    spans.append((last, end))
    return [(s, e) for s, e in spans if text[s:e].strip()]


def _hedged(clause):
    clause = _TELLING.sub(" ", clause)
    return bool(_HEDGE.search(clause) or _WILL.search(clause))


def measure(text, quote, value, *, identifier=False):
    """The five measurements for a proposal whose quote occurs in the message text; every one is None when the quote
    does not occur (the rules reject that proposal already). identifier: the slot links to a thing, so its value is
    an identifier (acme_lab, me) rather than words of the message."""
    found = _span(text, quote) if quote else None
    if found is None:
        return dict.fromkeys(FLAGS)
    start, end, whole = found
    ends = _sentence_ends(text)
    s_start = max((e for e in ends if e <= start), default=0)
    s_end = min((e for e in ends if e >= end), default=len(text))
    clauses = _clauses(text, s_start, s_end)
    # The clauses that hold the value; without a measurable value, the clauses the quote overlaps.
    holding = [i for i, (a, b) in enumerate(clauses)
               if value_in_quote(value, text[a:b], identifier=identifier)] if value_in_quote(value, value) else []
    if not holding:
        holding = [i for i, (a, b) in enumerate(clauses) if a < end and b > start] or list(range(len(clauses)))
    clause_text = " ".join(text[a:b] for a, b in (clauses[i] for i in holding))
    sentence = text[s_start:s_end]
    negated = bool(_NEGATION.search(clause_text))
    hedged = (_hedged(clause_text)
              or any(_CONDITION.search(text[a:b]) for a, b in clauses[:min(holding)])  # "If I win, I move to Paris"
              or any(len(_words(text[a:b])) <= 3 and _hedged(text[a:b]) for a, b in clauses))  # ", I think"
    asks = sentence.rstrip(" \t\n\"'”’»)").endswith("?") and not _REMEMBER.search(sentence)
    if asks and len(clauses) > 1:
        first = min(holding)
        last_words = len(_words(text[clauses[-1][0]:clauses[-1][1]]))
        # "I live in Zurich, do you know a dentist?" states first and asks after.
        if max(holding) < len(clauses) - 1 and last_words > 3 and not _INTERROGATIVE.search(text[clauses[first][0]:clauses[first][1]]):
            asks = False
    in_quote = value_in_quote(value, quote, identifier=identifier)
    if in_quote is False and _PRONOUN.match(quote):
        # A quote of just "I" points at the speaker's own statement: the value must stand in the clause it points at
        # ("I'm based in Sion these days"), not anywhere in the message.
        a, b = next(((a, b) for a, b in clauses if a <= start < b), (s_start, s_end))
        in_quote = value_in_quote(value, text[a:b], identifier=identifier)
    return {"wholeWords": whole, "valueInQuote": in_quote, "question": asks, "negated": negated, "hedged": hedged}
