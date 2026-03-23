def _always(next_char=None, prev_char=None):
    return True


def _next_is_boundary(next_char=None, **_):
    return next_char is None or next_char.isspace() or next_char in close_rules


def _prev_is_boundary(prev_char=None, **_):
    return prev_char is None or prev_char.isspace() or prev_char in open_rules


close_rules = {
    # Latin
    ".": _next_is_boundary,
    ",": _always,
    "?": _always,
    "!": _always,
    '"': _always,
    "\u201d": _always,  # right double quotation mark
    ")": _always,
    # CJK
    "\u3002": _always,  # 。
    "\u300d": _always,  # 」
    # Hebrew
    "\u05f3": _next_is_boundary,  # ׳ geresh
    "\u05f4": _next_is_boundary,  # ״ gershayim
    "\u05c3": _always,            # ׃ sof pasuq
}

open_rules = {
    # Latin
    "\u201c": _prev_is_boundary,  # left double quotation mark
    "(": _always,
    # CJK
    "\u300c": _always,  # 「
    "\u300e": _always,  # 『
    # Hebrew
    "\u05f4": _prev_is_boundary,  # ״ gershayim
}
