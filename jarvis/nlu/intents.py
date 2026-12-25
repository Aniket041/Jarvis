"""Phase 11D.3: Canonical intent metadata and deterministic pattern classification."""

from dataclasses import dataclass
import re

from .entities import EntityRegistry
from .normalizer import NormalizedInput
from .schema import EntityMatch, IntentResult

INTENT_METADATA: dict[str, dict[str, object]] = {
    'application.launch': {'permissions': ('app_launch',), 'available': True},
    'application.close': {'permissions': ('window_close',), 'available': True},
    'application.switch': {'permissions': ('window_focus',), 'available': False},
    'application.discover': {'permissions': ('app_catalog',), 'available': True},
    'browser.navigate': {'permissions': ('network_browser', 'confirmation'), 'available': True},
    'browser.search': {'permissions': ('network_browser', 'confirmation'), 'available': True},
    'keyboard.type': {'permissions': ('host_input',), 'available': False},
    'keyboard.shortcut': {'permissions': ('host_input',), 'available': False},
    'mouse.click': {'permissions': ('host_input',), 'available': False},
    'file.open': {'permissions': ('filesystem_read',), 'available': True},
    'file.create': {'permissions': ('filesystem_write',), 'available': False},
    'folder.open': {'permissions': ('filesystem_browse',), 'available': True},
    'system.query': {'permissions': (), 'available': True},
    'action.confirm': {'permissions': (), 'available': True},
    'action.cancel': {'permissions': (), 'available': True},
    'action.sequence': {'permissions': ('confirmation',), 'available': True},
    'clarification.required': {'permissions': (), 'available': True},
    'conversation.general': {'permissions': (), 'available': True},
    'action.unsupported': {'permissions': (), 'available': False},
}

_CONFIRM_SET = frozenset({'confirm action', 'confirm', 'yes confirm', 'proceed', 'do it'})
_CANCEL_SET = frozenset({'cancel', 'cancel action', 'never mind', 'abort', 'stop', 'no', 'no thanks'})
_DISCOVER_SET = frozenset({
    'list apps', 'list applications', 'show my apps', 'show apps',
    'what apps can you open', 'what apps are installed', 'refresh apps', 'refresh applications',
})
_SYSTEM_QUERY_RE = re.compile(
    r'^(?:what can you(?: actually)? do(?: on my computer)?|what are your capabilities|what technology do you use|'
    r'what technologies do you use|which technologies handle .+|what is your tech stack|'
    r'(?:can you |update )?(?:rewrite |update )?your own (?:python )?source (?:code|files).*|can you close your software.*|shut down my pc.*)$',
    re.I,
)

# Multi-step connectors
_SEQUENCE_SPLIT_RE = re.compile(
    r',?\s+(?:and\s+then|then|aur\s+phir|aur\s+fir|और\s+फिर|आणि\s+मग|ani\s+mag|'
    r'and(?=\s+(?:open|launch|start|close|quit|search|find|go|navigate|play|type|press|click|calculate)\b)|'
    r'aur(?=\s+.*(?:kholo|open|search|band|chalao)))\s+',
    re.I,
)

_OPEN_VERBS = r'(?:open(?:\s+up)?|launch|start(?:\s+up)?|bring\s+up|fire\s+up|run|navigate\s+to)'
_CLOSE_VERBS = r'(?:close|quit|exit|shut\s+down)'
_SWITCH_VERBS = r'(?:switch(?:\s+back)?\s+to|focus(?:\s+on)?|go\s+to(?:\s+the)?)'
_SEARCH_VERBS = r'(?:search(?:\s+for)?|look\s+up|google)'

_EN_LAUNCH_RE = re.compile(rf'^{_OPEN_VERBS}\s+(.+)$', re.I)
_EN_CLOSE_RE = re.compile(rf'^{_CLOSE_VERBS}\s+(.+)$', re.I)
_EN_SWITCH_RE = re.compile(rf'^{_SWITCH_VERBS}\s+(.+?)(?:\s+window)?$', re.I)
_EN_NAV_IN_APP_RE = re.compile(rf'^{_OPEN_VERBS}\s+(.+?)\s+(?:in|on|using)\s+(.+)$', re.I)
_EN_SEARCH_SITE_RE = re.compile(r'^(?:search|look\s+up)\s+(?:on\s+)?(youtube|you\s*tube|yt|google|github|wikipedia|wiki)\s+for\s+(.+)$', re.I)
_EN_SEARCH_ON_SITE_RE = re.compile(r'^(?:search|look\s+up)\s+(.+?)\s+(?:on|in)\s+(youtube|you\s*tube|yt|google|github|wikipedia|wiki)$', re.I)
_EN_SEARCH_IN_APP_RE = re.compile(r'^(?:in|on|using)\s+(?:that\s+|the\s+)?(chrome|google\s+chrome|edge|microsoft\s+edge|browser)\s+(?:search|look\s+up)(?:\s+for)?\s+(.+)$', re.I)
_EN_SEARCH_PLAIN_RE = re.compile(rf'^{_SEARCH_VERBS}\s+(.+)$', re.I)
_WATCH_SITE_RE = re.compile(r'^(?:i\s+want\s+to\s+)?watch\s+(?:something\s+on\s+)?(youtube|you\s*tube|yt)(?:\s+for\s+(.+))?$', re.I)

_HI_MR_LAUNCH_RE = re.compile(
    r'^(.+?)\s+(?:को\s+|ko\s+)?(kholo|khol\s+do|khol\s+dijiye|khol\s+sakte\s+(?:ho|hain)|खोलो|खोल\s+दो|खोल\s+दीजिए|खोलें|open\s+karo|chalao|chalu\s+karo|ughad|ughada|suru\s+kara|उघड|उघडा|सुरू\s+करा)$',
    re.I,
)
_HI_MR_CLOSE_RE = re.compile(
    r'^(.+?)\s+(?:को\s+|ko\s+)?(band\s+karo|band\s+kar\s+do|band\s+kar\s+sakte\s+(?:ho|hain)|बंद\s+करो|बंद\s+कर\s+दो|बंद\s+कर|बंद\s+करा|band\s+kara|close\s+karo)$',
    re.I,
)

_FOLDER_OPEN_RE = re.compile(r'^(?:open|show|browse)\s+(?:my\s+)?(.+?)\s+folder$', re.I)
_FILE_FIND_OPEN_RE = re.compile(r'^(?:find|locate|search\s+for)\s+(?:file\s+)?(.+?)\s+and\s+open(?:\s+it)?$', re.I)
_FILE_OPEN_RE = re.compile(r'^(?:open|find|locate)\s+(?:the\s+)?file\s+(.+)$', re.I)
_FILE_CREATE_RE = re.compile(r'^(?:create|make|new)\s+(?:a\s+)?(?:new\s+)?file\s+(?:called\s+|named\s+)?(.+)$', re.I)
_TYPE_RE = re.compile(r'^(?:type|write|enter|input)\s+(.+)$', re.I)
_SHORTCUT_RE = re.compile(r'^(?:press|hit|use(?:\s+shortcut)?)\s+(.+)$', re.I)
_CLICK_RE = re.compile(r'^(?:click|press|tap|select)\s+(?:on\s+)?(?:the\s+)?(.+?)(?:\s+button)?$', re.I)

_PRONOUN_TARGETS = frozenset({
    'it', 'that', 'this', 'that one', 'this one', 'that app', 'the app',
    'previous application', 'the previous application', 'last app', 'the last app',
    'previous app', 'the previous app', 'an app', 'something',
})


@dataclass(frozen=True)
class ClauseResult:
    intent: str
    entities: dict[str, str]
    entity_matches: tuple[EntityMatch, ...]
    method: str
    confidence: float
    clarification_needed: bool = False
    clarification_question: str | None = None
    context_references: dict[str, str] | None = None


def _build_result(
    norm: NormalizedInput,
    intent: str,
    entities: dict[str, object] | None = None,
    entity_matches: tuple[EntityMatch, ...] = (),
    *,
    method: str = 'deterministic',
    confidence: float = 1.0,
    clarification_needed: bool = False,
    clarification_question: str | None = None,
    context_references: dict[str, str] | None = None,
    steps: tuple[dict, ...] = (),
    reason: str | None = None,
) -> IntentResult:
    meta = INTENT_METADATA.get(intent, {'permissions': (), 'available': False})
    return IntentResult(
        original_text=norm.original,
        normalized_text=norm.core,
        intent=intent,
        entities=entities or {},
        entity_matches=entity_matches,
        method=method,
        confidence=confidence,
        required_permissions=tuple(meta['permissions']),
        execution_available=bool(meta['available']),
        clarification_needed=clarification_needed,
        clarification_question=clarification_question,
        context_references=context_references or {},
        steps=steps,
        reason=reason,
    )


def classify_single_clause(clause: str, registry: EntityRegistry) -> ClauseResult | None:
    """Classify one normalized clause deterministically using entity/alias/fuzzy rules."""
    text = clause.strip(' .!?।')
    if not text:
        return None
    low = text.casefold()

    if low in _CONFIRM_SET:
        return ClauseResult('action.confirm', {}, (), 'deterministic', 1.0)
    if low in _CANCEL_SET:
        return ClauseResult('action.cancel', {}, (), 'deterministic', 1.0)
    if low in _DISCOVER_SET:
        refresh = 'refresh' in low
        return ClauseResult('application.discover', {'target': 'refresh' if refresh else 'all'}, (), 'deterministic', 1.0)
    if _SYSTEM_QUERY_RE.match(text):
        return ClauseResult('system.query', {'query': text}, (), 'deterministic', 0.98)

    # 1. Typing / Shortcut / Mouse click
    if m := _TYPE_RE.match(text):
        payload = m.group(1).strip()
        if len(payload) >= 2 and payload[0] == payload[-1] and payload[0] in ('"', "'"):
            payload = payload[1:-1]
        return ClauseResult('keyboard.type', {'text': payload}, (), 'deterministic', 0.97)

    if m := _SHORTCUT_RE.match(text):
        sc_match = registry.resolve_shortcut(m.group(1))
        if sc_match is not None:
            return ClauseResult('keyboard.shortcut', {'shortcut': sc_match.canonical}, (sc_match,), sc_match.resolution, sc_match.confidence)

    if m := _CLICK_RE.match(text):
        ctrl = m.group(1).strip()
        if 'button' in low or ctrl.lower().startswith('button '):
            match = EntityMatch('control', ctrl, ctrl.lower(), ctrl, 'exact', 0.92)
            return ClauseResult('mouse.click', {'control': ctrl}, (match,), 'deterministic', 0.92)

    # 2. File & Folder intents
    if m := _FILE_FIND_OPEN_RE.match(text):
        fname = m.group(1).strip()
        match = EntityMatch('file', fname, fname, fname, 'exact', 0.96)
        return ClauseResult('file.open', {'file': fname, 'query': fname}, (match,), 'deterministic', 0.96)

    if m := _FILE_CREATE_RE.match(text):
        fname = m.group(1).strip()
        match = EntityMatch('file', fname, fname, fname, 'exact', 0.95)
        return ClauseResult('file.create', {'file': fname}, (match,), 'deterministic', 0.95)

    if m := _FILE_OPEN_RE.match(text):
        fname = m.group(1).strip()
        match = EntityMatch('file', fname, fname, fname, 'exact', 0.96)
        return ClauseResult('file.open', {'file': fname, 'query': fname}, (match,), 'deterministic', 0.96)

    if m := _FOLDER_OPEN_RE.match(text):
        raw_folder = m.group(1).strip()
        f_match = registry.resolve_folder(raw_folder)
        if f_match is not None:
            return ClauseResult('folder.open', {'folder': f_match.canonical}, (f_match,), f_match.resolution, f_match.confidence)
        return ClauseResult('folder.open', {'folder': raw_folder}, (), 'deterministic', 0.85)

    # 3. Hindi/Marathi launch & close before plain 'google ...' search
    hi_close = _HI_MR_CLOSE_RE.match(text)
    if hi_close is not None:
        close_raw = hi_close.group(1).strip()
        if close_raw.casefold() in _PRONOUN_TARGETS:
            return ClauseResult('application.close', {'reference': close_raw}, (), 'context', 0.88, context_references={'target': close_raw})
        app_match = registry.resolve_application(close_raw)
        return ClauseResult('application.close', {'application': app_match.value}, (app_match,), app_match.resolution, app_match.confidence)

    hi_open = _HI_MR_LAUNCH_RE.match(text)
    if hi_open is not None:
        open_raw = hi_open.group(1).strip()
        site_match = registry.resolve_website(open_raw)
        if site_match is not None:
            key = 'url' if site_match.kind == 'url' else 'website'
            return ClauseResult('browser.navigate', {key: site_match.canonical}, (site_match,), site_match.resolution, site_match.confidence)
        app_match = registry.resolve_application(open_raw)
        return ClauseResult('application.launch', {'application': app_match.value}, (app_match,), app_match.resolution, app_match.confidence)

    # 4. Browser search & navigate
    if m := _EN_SEARCH_SITE_RE.match(text):
        site_match = registry.resolve_website(m.group(1))
        query = m.group(2).strip()
        if site_match:
            return ClauseResult(
                'browser.search',
                {'website': site_match.canonical, 'query': query},
                (site_match,),
                site_match.resolution,
                0.97,
            )

    if m := _EN_SEARCH_ON_SITE_RE.match(text):
        query = m.group(1).strip()
        site_match = registry.resolve_website(m.group(2))
        if site_match:
            return ClauseResult(
                'browser.search',
                {'website': site_match.canonical, 'query': query},
                (site_match,),
                site_match.resolution,
                0.97,
            )

    if m := _EN_SEARCH_IN_APP_RE.match(text):
        app_match = registry.resolve_application(m.group(1))
        query = m.group(2).strip()
        return ClauseResult(
            'browser.search',
            {'website': 'google', 'query': query, 'browser': app_match.value or m.group(1)},
            (app_match,),
            app_match.resolution,
            0.95,
        )

    if m := _EN_SEARCH_PLAIN_RE.match(text):
        query = m.group(1).strip()
        # Check if "search YouTube" (navigate/search) vs "search Python tutorials"
        site_match = registry.resolve_website(query)
        if site_match and query.casefold() in {'youtube', 'you tube', 'yt'}:
            return ClauseResult(
                'browser.search',
                {'website': 'google', 'query': site_match.value},
                (site_match,),
                'deterministic',
                0.93,
            )
        return ClauseResult('browser.search', {'website': 'google', 'query': query}, (), 'deterministic', 0.94)

    if m := _WATCH_SITE_RE.match(text):
        site_match = registry.resolve_website(m.group(1))
        query = (m.group(2) or '').strip()
        if site_match:
            if query:
                return ClauseResult('browser.search', {'website': site_match.canonical, 'query': query}, (site_match,), 'deterministic', 0.94)
            return ClauseResult('browser.navigate', {'website': site_match.canonical}, (site_match,), 'deterministic', 0.94)

    if m := _EN_NAV_IN_APP_RE.match(text):
        target_raw, app_raw = m.group(1).strip(), m.group(2).strip()
        site_match = registry.resolve_website(target_raw)
        app_match = registry.resolve_application(app_raw)
        if site_match is not None:
            return ClauseResult(
                'browser.navigate',
                {'website': site_match.canonical, 'browser': app_match.value or app_raw},
                (site_match, app_match),
                site_match.resolution,
                min(site_match.confidence, app_match.confidence if app_match.resolution != 'none' else 0.8),
            )

    # 4. Switch application
    if m := _EN_SWITCH_RE.match(text):
        target_raw = m.group(1).strip()
        if target_raw.casefold() in _PRONOUN_TARGETS:
            return ClauseResult('application.switch', {'reference': target_raw}, (), 'context', 0.85, context_references={'target': target_raw})
        app_match = registry.resolve_application(target_raw)
        return ClauseResult('application.switch', {'application': app_match.value, 'window': app_match.value}, (app_match,), app_match.resolution, app_match.confidence)

    # 5. Close application (EN + HI/MR)
    close_raw = None
    if m := _EN_CLOSE_RE.match(text):
        close_raw = m.group(1).strip()
    elif m := _HI_MR_CLOSE_RE.match(text):
        close_raw = m.group(1).strip()
    if close_raw is not None:
        if close_raw.casefold() in _PRONOUN_TARGETS:
            return ClauseResult('application.close', {'reference': close_raw}, (), 'context', 0.88, context_references={'target': close_raw})
        app_match = registry.resolve_application(close_raw)
        if app_match.candidates and len(app_match.candidates) > 1 and not app_match.canonical:
            return ClauseResult(
                'clarification.required',
                {'application': close_raw},
                (app_match,),
                app_match.resolution,
                app_match.confidence,
                clarification_needed=True,
                clarification_question=f"Multiple apps match {close_raw!r}: {', '.join(app_match.candidates)}. Which one should I close?",
            )
        return ClauseResult('application.close', {'application': app_match.value}, (app_match,), app_match.resolution, app_match.confidence)

    # 6. Launch / Navigate / Folder / File (EN + HI/MR)
    open_raw = None
    if m := _EN_LAUNCH_RE.match(text):
        open_raw = m.group(1).strip()
    elif m := _HI_MR_LAUNCH_RE.match(text):
        open_raw = m.group(1).strip()
    if open_raw is not None:
        if open_raw.casefold() in _PRONOUN_TARGETS:
            return ClauseResult('application.launch', {'reference': open_raw}, (), 'context', 0.88, context_references={'target': open_raw})
        # Check website/URL first
        site_match = registry.resolve_website(open_raw)
        if site_match is not None:
            key = 'url' if site_match.kind == 'url' else 'website'
            return ClauseResult('browser.navigate', {key: site_match.canonical}, (site_match,), site_match.resolution, site_match.confidence)
        # Check folder
        folder_match = registry.resolve_folder(open_raw)
        if folder_match is not None:
            return ClauseResult('folder.open', {'folder': folder_match.canonical}, (folder_match,), folder_match.resolution, folder_match.confidence)
        # Check filename with extension
        if re.fullmatch(r'[A-Za-z0-9_.-]+\.[A-Za-z0-9]{1,6}', open_raw):
            f_match = EntityMatch('file', open_raw, open_raw, open_raw, 'exact', 0.94)
            return ClauseResult('file.open', {'file': open_raw, 'query': open_raw}, (f_match,), 'deterministic', 0.94)
        # Check application
        app_match = registry.resolve_application(open_raw)
        if app_match.candidates and len(app_match.candidates) > 1 and not app_match.canonical:
            return ClauseResult(
                'clarification.required',
                {'application': open_raw},
                (app_match,),
                app_match.resolution,
                app_match.confidence,
                clarification_needed=True,
                clarification_question=f"Multiple apps match {open_raw!r}: {', '.join(app_match.candidates)}. Which one do you mean?",
            )
        return ClauseResult('application.launch', {'application': app_match.value}, (app_match,), app_match.resolution, app_match.confidence)

    # 7. Check if standalone website / app / folder? No, avoid false positives on bare nouns.
    return None


def split_sequence_clauses(text: str) -> list[str]:
    parts = [p.strip(' ,.!?।') for p in _SEQUENCE_SPLIT_RE.split(text) if p and p.strip(' ,.!?।')]
    if len(parts) == 1:
        # Handle "Open A and B" / "Launch A and B"
        m = re.fullmatch(rf'({_OPEN_VERBS})\s+([A-Za-z0-9 ._-]+?)\s+and\s+([A-Za-z0-9 ._-]+)', parts[0], re.I)
        if m:
            verb, first, second = m.group(1), m.group(2).strip(), m.group(3).strip()
            return [f'{verb} {first}', f'{verb} {second}']
    return parts
