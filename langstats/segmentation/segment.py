from langstats.segmentation.rules import close_rules, open_rules


def segment(text):
    if not text:
        return []

    results = []
    n = len(text)
    prev = None
    phrase_start = 0
    open_len = 0
    close_start = None  # absolute index; converted to relative on emit

    def emit(end):
        nonlocal phrase_start, open_len, close_start
        length = end - phrase_start
        if length > 0:
            rel_close = (close_start - phrase_start) if close_start is not None else length
            results.append((phrase_start, open_len, rel_close, length))
        phrase_start = end
        open_len = 0
        close_start = None

    i = 0
    while i < n:
        cur = text[i]
        nxt = text[i + 1] if i + 1 < n else None

        # --- CLOSING STATE ---
        if close_start is not None:
            if cur in close_rules and close_rules[cur](next_char=nxt):
                prev = cur
                i += 1
                continue
            if cur.isspace():
                if nxt is None or not nxt.isspace():
                    emit(i + 1)
                    prev = cur
                    i += 1
                    continue
                else:
                    prev = cur
                    i += 1
                    continue
            # Non-closing, non-space: terminate closing marker, don't consume cur
            emit(i)
            # fall through

        # --- NEWLINE ---
        if cur == "\n":
            close_start = i
            emit(i + 1)
            prev = cur
            i += 1
            continue

        # --- ATTEMPT CLOSE ---
        if cur in close_rules and close_rules[cur](next_char=nxt):
            close_start = i
            prev = cur
            i += 1
            continue

        # --- ATTEMPT OPEN ---
        if cur in open_rules and open_rules[cur](prev_char=prev):
            if i == phrase_start + open_len:
                # still in opening region — extend
                open_len = i + 1 - phrase_start
            else:
                # mid-phrase: emit current phrase (no closing marker), start new one
                emit(i)
                open_len = 1
            prev = cur
            i += 1
            continue

        # --- REGULAR CHARACTER ---
        prev = cur
        i += 1

    # flush
    if phrase_start < n:
        length = n - phrase_start
        rel_close = (close_start - phrase_start) if close_start is not None else length
        results.append((phrase_start, open_len, rel_close, length))

    return results
