"""Hashable order keys. Keep request spelling separately for wire records."""
import re
from functools import lru_cache

ECOSYSTEMS = ('plain', 'wren', 'heron', 'crane')
NUM = r'(?:0|[1-9][0-9]{0,8})'
CORE = rf'{NUM}\.{NUM}\.{NUM}'
IDS = r'[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*'
GRAMMAR = {
    'plain': re.compile(CORE),
    'wren': re.compile(rf'({CORE})(?:-({IDS}))?(?:\+{IDS})?'),
    'heron': re.compile(rf'(?:({NUM})!)?({NUM}(?:\.{NUM}){{0,4}})(?:(a|b|rc|\.post|\.dev)({NUM}))?'),
    'crane': re.compile(rf'(?:({NUM}):)?([0-9][0-9A-Za-z.+~]*)(?:-([0-9A-Za-z.+~]+))?'),
}
SUFFIX = ('.dev', 'a', 'b', 'rc', None, '.post')


def crane_part(part):
    # End each non-digit run with 0, between tilde and letters. A missing
    # numeric run has value zero. Append a terminal run for prefix comparisons.
    key = []
    pos = 0
    while pos < len(part):
        while pos < len(part) and not part[pos].isdigit():
            ch = part[pos]
            key.append({'~': -1, '.': 123, '+': 124}.get(ch, ord(ch)))
            pos += 1
        start = pos
        while pos < len(part) and part[pos].isdigit():
            pos += 1
        if pos - start > 9:
            raise ValueError
        key.extend((0, int(part[start:pos] or '0')))
    return (*key, 0)


def prerelease(item):
    if not item.isdigit():
        return 0, item
    if not re.fullmatch(NUM, item):
        raise ValueError
    return 1, int(item)


@lru_cache(32768)
def version(v, eco='plain'):
    if type(v) is not str or len(v) > 64 or not (m := GRAMMAR[eco].fullmatch(v)):
        raise ValueError
    if eco == 'plain':
        return tuple(map(int, v.split('.')))
    if eco == 'wren':
        return version(m[1]), m[2] is None, tuple(map(prerelease, m[2].split('.'))) if m[2] else ()
    epoch = int(m[1] or 0)
    if eco == 'heron':
        parts = tuple(map(int, m[2].split('.')))
        return epoch, parts + (0,)*(5-len(parts)), SUFFIX.index(m[3]), int(m[4] or 0)
    return epoch, crane_part(m[2]), crane_part(m[3] or '0')
