"""Phase 11D.1: Reusable natural-language input normalization pipeline."""

from dataclasses import dataclass
import re
import unicodedata

_QUOTED_RE = re.compile(r'"([^"]+)"|\'([^\']+)\'')
_URL_RE = re.compile(r'\bhttps?://[^\s<>"\']+|(?:www\.)[^\s<>"\']+\.[a-z]{2,}\b', re.I)
_DOMAIN_RE = re.compile(r'\b[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.(?:com|org|net|io|dev|in|co\.in|edu|gov)\b', re.I)
_FILENAME_RE = re.compile(r'\b[A-Za-z0-9_.-]+\.(?:txt|md|py|json|csv|pdf|docx|xlsx|html|log|yaml|yml)\b')

_NEGATION_RE = re.compile(
    r"(?:^|[\s,])(?:do not|don't|does not|doesn't|did not|didn't|cannot|can't|won't|will not|"
    r"never|not(?!\s+installed\b)|without|instead of|avoid|stop|don't ever|mat|nahi|nahin|nako|naka|"
    r"मत|नहीं|नको|नका|नाही)(?=$|[\s,.!?।])",
    re.I,
)
_HYPOTHETICAL_RE = re.compile(
    r"\b(?:what if|what would(?: happen)?|hypothetically|suppose|if i|if you|in theory)\b",
    re.I,
)
_META_RE = re.compile(
    r"\b(?:explain(?: the command| the sentence| what)?|for example|example of|quoted|he said|she said|"
    r"what does .+ mean|how do i use)\b",
    re.I,
)

# Conversational/polite lead-ins that never change the core command when stripped.
_LEADIN_PATTERNS = (
    re.compile(r'^(?:one more thing|another thing)[.,]?\s+', re.I),
    re.compile(r'^(?:hey\s+jarvis|jarvis)[,:\s]+', re.I),
    re.compile(r'^(?:hi|hello|okay|ok|alright|well|so|now)[,:\s]+', re.I),
    re.compile(r'^and\s+(?=(?:in|on|using|now|then|open|launch|start|close|search|find|type|press|click)\b)', re.I),
    re.compile(r'^(?:please|pls|kindly|kripya|कृपया|zara|जरा)[,:\s]+', re.I),
    re.compile(r'^(?:can|could|would|will)\s+you\s+(?:please\s+|kindly\s+)?', re.I),
    re.compile(r'^(?:kya\s+aap|क्या\s+आप)\s+', re.I),
    re.compile(r'^(?:i\s+want\s+(?:you\s+)?to|i\s+would\s+like\s+(?:you\s+)?to|i\'d\s+like\s+(?:you\s+)?to)\s+', re.I),
)
_TRAILER_PATTERNS = (
    re.compile(r',?\s+(?:for me|please|pls|kindly|right now|now|na|ना)(?:[,.\s!?।]*)$', re.I),
    re.compile(r',?\s+(?:please|pls|kindly)(?:[,.\s!?।]*)$', re.I),
)

_TYPING_PREFIX_RE = re.compile(
    r'^(?:(?:please\s+|can\s+you\s+|could\s+you\s+)?(?:type|write|enter|input))\s+(.+)$',
    re.I,
)

_DEVANAGARI_RE = re.compile(r'[\u0900-\u097F]')
_HINGLISH_MARKERS = frozenset({
    'kholo', 'khol', 'band', 'karo', 'kardo', 'dijiye', 'aur', 'phir', 'fir',
    'dhundo', 'khojo', 'dikhao', 'chalao', 'chalu', 'mera', 'meri', 'ko', 'me', 'par',
})
_MARATHI_MARKERS = frozenset({
    'ughada', 'ughad', 'suru', 'kara', 'banda', 'ani', 'mag', 'dakhva', 'shodha',
})


@dataclass(frozen=True)
class NormalizedInput:
    original: str
    normalized: str
    core: str
    language_hint: str
    quoted_segments: tuple[str, ...]
    urls: tuple[str, ...]
    filenames: tuple[str, ...]
    has_negation: bool
    is_hypothetical: bool
    is_meta_question: bool
    preserved_literal: str | None = None

    @property
    def is_guarded(self) -> bool:
        return self.has_negation or self.is_hypothetical or self.is_meta_question


def _detect_language(text: str) -> str:
    has_deva = bool(_DEVANAGARI_RE.search(text))
    tokens = set(re.findall(r'[a-z]+', text.casefold()))
    has_mr_words = bool(tokens & _MARATHI_MARKERS) or any(w in text for w in ('उघड', 'उघडा', 'आणि', 'दाखवा', 'शोधा', 'सुरू'))
    has_hi_words = bool(tokens & _HINGLISH_MARKERS) or any(w in text for w in ('खोलो', 'खोल', 'करो', 'और', 'फिर', 'ढूंढो', 'दिखाओ'))
    if has_mr_words:
        return 'mr' if has_deva or not (tokens - _MARATHI_MARKERS) else 'mixed'
    if has_hi_words or has_deva:
        return 'hi' if has_deva else 'mixed'
    return 'en'


def normalize_input(text: str) -> NormalizedInput:
    """Normalize natural language input while preserving quotes, URLs, filenames, negations, and typing text."""
    original = text if isinstance(text, str) else str(text)
    unicode_clean = unicodedata.normalize('NFKC', original).replace('\u2019', "'").replace('\u2018', "'")
    unicode_clean = unicode_clean.replace('\u201c', '"').replace('\u201d', '"')
    normalized = ' '.join(unicode_clean.split())

    quoted = tuple(m[0] or m[1] for m in _QUOTED_RE.findall(normalized))
    raw_urls = _URL_RE.findall(normalized)
    without_urls = _URL_RE.sub(' ', normalized)
    urls = tuple(dict.fromkeys(raw_urls + _DOMAIN_RE.findall(without_urls)))
    filenames = tuple(dict.fromkeys(_FILENAME_RE.findall(normalized)))

    has_negation = bool(_NEGATION_RE.search(normalized))
    is_hypothetical = bool(_HYPOTHETICAL_RE.search(normalized))
    is_meta_question = bool(_META_RE.search(normalized))

    # Preserve literal payload for typing requests before stripping trailers.
    preserved_literal: str | None = None
    typing_match = _TYPING_PREFIX_RE.match(normalized.rstrip('.!?।'))
    if typing_match and not (has_negation or is_hypothetical or is_meta_question):
        raw_payload = typing_match.group(1).strip()
        if len(raw_payload) >= 2 and raw_payload[0] == raw_payload[-1] and raw_payload[0] in ('"', "'"):
            raw_payload = raw_payload[1:-1]
        preserved_literal = raw_payload

    core = normalized.rstrip('.!?।').strip()
    if not (has_negation or is_hypothetical or is_meta_question):
        changed = True
        while changed:
            changed = False
            for pattern in _LEADIN_PATTERNS:
                updated = pattern.sub('', core, count=1).strip()
                if updated and updated != core:
                    core = updated
                    changed = True
            for pattern in _TRAILER_PATTERNS:
                updated = pattern.sub('', core, count=1).strip()
                if updated and updated != core:
                    core = updated
                    changed = True

    return NormalizedInput(
        original=original,
        normalized=normalized,
        core=core,
        language_hint=_detect_language(normalized),
        quoted_segments=quoted,
        urls=urls,
        filenames=filenames,
        has_negation=has_negation,
        is_hypothetical=is_hypothetical,
        is_meta_question=is_meta_question,
        preserved_literal=preserved_literal,
    )
