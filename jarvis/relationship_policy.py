"""Local SQLite proposal validation. Only reviewed templates reach SQLite."""
import json
import re
import sqlite3

from .relationship_design import Design, verify

FIELDS = {'presence': ['required', 'optional'], 'sharing': ['many', 'unique'],
          'timing': ['immediate', 'deferred']}
FORMAT = {'type': 'object', 'additionalProperties': False,
          'properties': {k: {'type': 'string', 'enum': v + ['unknown']} for k, v in FIELDS.items()},
          'required': list(FIELDS)}


def propose(link, choice):
    if not isinstance(choice, dict) or choice.keys() != FIELDS.keys():
        return None
    if any(choice[k] not in options for k, options in FIELDS.items()):
        return None
    try:
        design = Design.parse(*link, **choice)
        verify(design)
    except ValueError:
        return None
    return design


UNSUPPORTED = re.compile(
    r'\b(?:cascad\w*|delet\w*|remov\w*|eras\w*|purg\w*|wipe\w*|'
    r'cross[- ]tenant|partial\w*|set null|trigger\w*|self[- ]refer\w*)\b', re.I)
QUESTIONS = """Use SQLite terminology. Consider the row being inserted as the child.
First check if that child may exist with NO assignment, including an empty or vacant child.
If yes, presence is optional. If a link must always be present, presence is required.
Independently, can two different children reference the identical assigned parent?
If yes, sharing is many. If a second assignment is forbidden, sharing is unique.
Can a non-null reference precede its target within the same transaction?
If yes, timing is deferred. If it must exist on insertion, timing is immediate.
Return unknown for missing facts. Never infer one property from another.
Only simple, same-tenant foreign keys on integers are supported."""


def unsupported(item):
    return (bool(UNSUPPORTED.search(item['brief']))
            or item['link'][0].partition('.')[0].lower() == item['link'][1].partition('.')[0].lower())


OTHER = re.compile(
    r'\b(?:detach\w*|unlink\w*|soft[- ]?delete|archiv\w* automatically|'
    r'propagat\w*|set default|renam\w*|uuid|text key|polymorphic|recursive|'
    r'between tenants|another tenant|across tenants|outside (?:the|its) tenant|'
    r'eventually|unspecified|undecided|unclear|not sure|either|perhaps|'
    r"(?:not|never|don['’]t|cannot|can['’]t) (?:\w+ ){0,3}"
    r'(?:immediate\w*|deferred|at insert\w*|before|until|commit|on insert\w*)|'
    r'never (?:check|validate)|no (?:timing|deadline)|ignore\w*)\b', re.I)
EARLY = re.compile(
    r'\b(?:immediate(?:ly)?|(?:on|at|during|upon) (?:the )?(?:insert(?:ion)?|statement boundary)'
    r'|before (?:the )?(?:insert(?:ion)?|[\w -]{1,48} (?:is|are) inserted)'
    r'|must already exist|parent (?:must )?come[s]? first|by statement end)\b', re.I)
LATE = re.compile(
    r'\b(?:deferred|(?:by|at|until|before|on) (?:transaction )?commit|'
    r'end of (?:the )?transaction|(?:later|afterwards) (?:in|within) (?:the )?(?:same )?transaction'
    r'|child (?:may|can) (?:come|arrive) first)\b', re.I)


def timing(item):
    text = ' '.join(item['brief'].split())
    if not 1 <= len(text) <= 1200 or unsupported(item) or OTHER.search(text):
        return None
    early, late = bool(EARLY.search(text)), bool(LATE.search(text))
    if early == late:
        return None
    return 'immediate' if early else 'deferred'


def checked(item, choice):
    required = timing(item)
    if required is None or not isinstance(choice, dict) or choice.keys() != FIELDS.keys():
        return None
    if any(choice[k] not in allowed for k, allowed in FIELDS.items()):
        return None
    # Only timing can be corrected, using explicit evidence from the brief.
    return propose(item['link'], dict(choice, timing=required))


def suggest(parts, session):
    """Return a preview command. Do not dispatch it or append to chat history."""
    from .chat import DEFAULT_MODEL
    from httpx import HTTPError
    from ollama import ResponseError

    usage = ('/db suggest child.column parent.column tenant description. '
             'Use synthetic details only. Specify whether the link is optional, '
             'whether parents may be shared, and when references must exist.')
    if len(parts) < 4:
        return usage
    link = parts[:3]
    item = dict(link=link, brief=' '.join(parts[3:]))
    try:
        Design.parse(*link, 'required', 'many', 'immediate')
    except ValueError:
        return usage
    if timing(item) is None:
        return ('No suggestion. The request is unsupported or the timing is unclear. '
                'Specify one deadline, such as "at insertion" or "by commit".')
    if session is None or session.model != DEFAULT_MODEL:
        return 'Suggestion requires the tested local Qwen3 4B model. Use /db design for explicit policies.'
    try:
        reply = session.client.chat(model=session.model, messages=[
            dict(role='system', content=QUESTIONS), dict(role='user', content=item['brief'])],
            format=FORMAT, options=dict(temperature=0.15, seed=101, num_ctx=2048, num_predict=64))
        design = checked(item, json.loads(reply.message.content))
    except (ValueError, TypeError, HTTPError, ResponseError, OSError, sqlite3.Error, RuntimeError):
        design = None
    if design is None:
        return 'No verified suggestion. Specify the policies explicitly with /db design.'
    command = ' '.join(['/db design', *link, design.presence, design.sharing, design.timing])
    return ('Preview only. Synthetic SQLite checks passed. Review the three policy choices '
            'before using this command. No project database was opened.\n' + command)
