"""Reviewed solutions for four retired development cases, kept outside inference prompts."""
from graphlib import CycleError, TopologicalSorter


def decode(chunks, limit):
    frames = []
    buffer = bytearray()
    for chunk in chunks:
        buffer.extend(chunk)
        start = 0
        while len(buffer) - start >= 2:
            length = int.from_bytes(buffer[start:start + 2], "big")
            if length > limit:
                raise ValueError("Frame exceeds limit")
            end = start + 2 + length
            if end > len(buffer):
                break
            frames.append(bytes(buffer[start + 2:end]))
            start = end
        del buffer[:start]
    if buffer:
        raise ValueError("Truncated frame")
    return frames


def advance(committed, arrivals):
    pending = {offset for offset in arrivals if offset > committed}
    while committed + 1 in pending:
        committed += 1
        pending.remove(committed)
    return committed, sorted(pending)


def waves(graph):
    sorter = TopologicalSorter()
    for node, prerequisites in graph.items():
        sorter.add(node, *set(prerequisites))
    try:
        sorter.prepare()
    except CycleError as exc:
        raise ValueError("Cyclic prerequisites") from exc
    result = []
    while sorter.is_active():
        ready = sorted(sorter.get_ready())
        result.append(ready)
        sorter.done(*ready)
    return result


def migrate(conn):
    conn.execute("SAVEPOINT items_version_1")
    try:
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS items_name_unique ON items(name)")
        conn.execute("CREATE TABLE IF NOT EXISTS versions(v INTEGER PRIMARY KEY)")
        conn.execute("INSERT INTO versions(v) VALUES (1) ON CONFLICT(v) DO NOTHING")
    except BaseException:
        conn.execute("ROLLBACK TO items_version_1")
        conn.execute("RELEASE items_version_1")
        raise
    conn.execute("RELEASE items_version_1")
