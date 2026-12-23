"""Exact local app commands spoken in Hindi, Hinglish or Marathi."""
import re
import unicodedata

APPS = {
    'calculator': 'calculator', 'कैलकुलेटर': 'calculator', 'कॅल्क्युलेटर': 'calculator',
    'notepad': 'notepad', 'नोटपैड': 'notepad', 'नोटपॅड': 'notepad',
    'browser': 'browser', 'ब्राउज़र': 'browser', 'ब्राउजर': 'browser', 'ब्राउझर': 'browser',
}
VERBS = {
    'खोलें': ('open', 'hi'),
    'खोल दो': ('open', 'hi'), 'खोलो': ('open', 'hi'), 'khol do': ('open', 'hi'),
    'बंद करो': ('close', 'hi'), 'band karo': ('close', 'hi'),
    'kholo': ('open', 'hi'), 'खोल दीजिए': ('open', 'hi'),
    'khol dijiye': ('open', 'hi'), 'बंद कर दो': ('close', 'hi'), 'band kar do': ('close', 'hi'),
    'उघड': ('open', 'mr'), 'उघडा': ('open', 'mr'), 'सुरू करा': ('open', 'mr'),
    'ughada': ('open', 'mr'), 'suru kara': ('open', 'mr'), 'band kara': ('close', 'mr'),
    'बंद कर': ('close', 'mr'), 'बंद करा': ('close', 'mr'),
}


def app_command(text):
    words = ' '.join(unicodedata.normalize('NFC', text.casefold()).split()).rstrip('.!?।')
    words = re.sub(r'^(?:please|कृपया)[, ]+', '', words)
    app, _, verb = words.partition(' ')
    if verb.startswith(('को ', 'ko ')):
        verb = verb.split(' ', 1)[1]
        if verb not in VERBS or VERBS[verb][1] != 'hi':
            return None
    if app in APPS and verb in VERBS:
        action, language = VERBS[verb]
        return action, APPS[app], language
    return None


def spoken_reply(text, language):
    match = re.fullmatch(r'Launch requested for (.+)\.', text)
    if match and language in {'hi', 'mr'}:
        return (match[1] + ' खोलने का अनुरोध भेज दिया है।' if language == 'hi'
                else match[1] + ' उघडण्याची विनंती पाठवली आहे.')
    return text
