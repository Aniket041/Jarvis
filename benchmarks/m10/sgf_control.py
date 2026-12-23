def parse(input_string):
    """Independent development control using a token stream and a parent stack."""
    import re

    if not input_string.startswith('(') or not input_string.endswith(')'):
        raise ValueError('tree missing')
    token = re.compile(r'\[(?:\\.|[^\]\\])*\]|[A-Za-z]+|[();]', re.DOTALL)
    frames = []
    top = current = key = None
    i = 0
    while i < len(input_string):
        match = token.match(input_string, i)
        if not match:
            raise ValueError('properties without delimiter')
        word = match.group()
        i = match.end()
        if word.startswith('['):
            if key is None:
                raise ValueError('properties without delimiter')
            chars = re.findall(r'\\.|.', word[1:-1], re.DOTALL)
            text = ''.join(c[-1] for c in chars if c != '\\\n')
            current.properties[key].append(re.sub(r'[^\S\n]', ' ', text))
            continue
        if key and not current.properties[key]:
            raise ValueError('properties without delimiter')
        key = None
        if word == '(':
            frames.append(current)
            current = None
        elif word == ')':
            if current is None or not frames:
                raise ValueError('tree with no nodes')
            current = frames.pop()
        elif word == ';':
            if not frames:
                raise ValueError('tree missing')
            parent = current if current is not None else frames[-1]
            current = SgfTree()
            if parent is not None:
                parent.children.append(current)
            elif top is None:
                top = current
            else:
                raise ValueError('tree missing')
        else:
            if current is None:
                raise ValueError('tree with no nodes')
            if not word.isupper():
                raise ValueError('property must be in uppercase')
            current.properties[word] = []
            key = word
    if frames or top is None:
        raise ValueError('tree missing')
    return top
