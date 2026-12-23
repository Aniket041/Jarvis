"""Read-only Windows navigation vocabulary for the preview planner."""
import re
import unicodedata


# A phrase can propose only an existing, eligible button. Multiple matching
# controls or conflicting directions always require clarification.
NAVIGATION = (
    (('Find', 'Search', 'Find text', 'Find in page'),
     r'(?:find|search(?: for)?|look for) (?:some )?text|'
     r'(?:text|टेक्स्ट|मजकूर|शब्द) (?:dhundo|dhundho|dhoondo|khojo|खोजो|खोजें|ढूंढो|शोधा)'),
    (('Zoom in', 'Increase zoom'),
     r'(?:increase|raise) (?:the )?zoom|zoom (?:in|badhao|badha do|बढ़ाओ|वाढवा)|'
     r'make (?:the text|it|this) (?:larger|bigger)|'
     r'(?:टेक्स्ट|अक्षर|अक्षरे|मजकूर) (?:बड़े|बड़ा|मोठी|मोठा) (?:करो|करें|करा)'),
    (('Zoom out', 'Decrease zoom'),
     r'(?:decrease|reduce) (?:the )?zoom|zoom (?:out|kam karo|kam kar do|कम करो|कमी करा)|'
     r'make (?:the text|it|this) (?:smaller|tinier)|'
     r'(?:टेक्स्ट|अक्षर|अक्षरे|मजकूर) (?:छोटे|छोटा|लहान) (?:करो|करें|करा)'),
    (('Next page',),
     r'(?:go (?:to )?)?(?:the )?(?:next|following) page|'
     r'(?:agla|agale|अगला|अगले|पुढचे|पुढील|पुढच्या) (?:page|पान|पानावर|पृष्ठ|पेज|पन्ना|पन्ने)'
     r'(?: पर)? (?:dikhao|kholo|दिखाओ|खोलो|उघडा|दाखवा|जा|जाओ)'),
    (('Previous page', 'Page back'),
     r'(?:go (?:to )?)?(?:(?:the )?previous page|back (?:a|one) page)|'
     r'(?:pichla|pichhla|pichle|पिछला|पिछले|मागील|मागच्या) (?:page|पान|पानावर|पृष्ठ|पेज|पन्ना|पन्ने)'
     r'(?: पर)? (?:dikhao|kholo|दिखाओ|खोलो|उघडा|दाखवा|जा|जाओ)'),
    (('Help', 'Show help'),
     r'(?:open|show) help|(?:help|मदत|सहायता|मदद) (?:dikhao|दिखाओ|दाखवा|खोलो|उघडा)'),
    (('Details', 'Show details'),
     r'(?:details|विवरण|जानकारी|तपशील) (?:dikhao|दिखाओ|दाखवा|खोलो|उघडा)'),
)
REFUSAL = re.compile(
    r'(?:^|[\s,])(?:not|nothing|neither|no|cancel|stop|avoid|मत|नहीं|नको|नका|नाही|mat|nahi|nahin|'
    r'nako|naka|bhejo|भेजो|पाठवा|हटाओ|मिटाओ|हटवा|काढा|खरीदो|खरेदी|becho|hatao|मंजूर)(?=$|[\s,.!?।])')
SEPARATOR = re.compile(r'\s+(?:(?:and\s+)?then|aur phir|aur fir|और फिर|आणि मग|ani mag)\s+', re.I)


def normalized(text):
    return ' '.join(unicodedata.normalize('NFKC', text).casefold().split()).rstrip(' .?!।')


def navigation_names(goal):
    key = normalized(goal).removeprefix('please ')
    for names, pattern in NAVIGATION:
        if re.fullmatch(pattern, key):
            return names
    return ()


def grounded(goal, label):
    """Disallow unrelated model guesses for common navigation buttons."""
    cues = {
        'find': {'find', 'search', 'lookup', 'खोज', 'शोध'},
        'help': {'help', 'assistance', 'support', 'मदद', 'मदत', 'सहायता'},
        'zoom in': {'zoom', 'enlarge', 'magnify', 'larger', 'bigger'},
        'zoom out': {'zoom', 'shrink', 'reduce', 'smaller'},
        'next page': {'next', 'following', 'ahead', 'forward'},
        'previous page': {'previous', 'back', 'earlier'},
        'show details': {'more', 'information', 'details', 'info', 'विवरण', 'तपशील'},
    }
    name = normalized(label)
    if name not in cues:
        return True
    words = set(normalized(goal).split())
    if name.startswith('zoom'):
        return bool(words & (cues[name] - {'zoom'})) and 'zoom' not in words
    return bool(words & cues[name])
