from __future__ import annotations

from dataclasses import dataclass

from langstats.trie.encoding import UNKNOWN_CODE


@dataclass(frozen=True)
class CommittedCode:
    code: int
    suffix: str
    offset: int
    length: int


@dataclass(frozen=True)
class BufferState:
    text: str
    code: int
    offset: int


def suffix_walk(text, suffix_to_code):
    committed = []
    buffer = ""
    offset = 0

    for char in text:
        candidate = buffer + char
        if candidate in suffix_to_code:
            buffer = candidate
        else:
            if buffer:
                committed.append(CommittedCode(
                    code=suffix_to_code[buffer],
                    suffix=buffer,
                    offset=offset,
                    length=len(buffer),
                ))
                offset += len(buffer)

            if char in suffix_to_code:
                buffer = char
            else:
                committed.append(CommittedCode(
                    code=UNKNOWN_CODE,
                    suffix=char,
                    offset=offset,
                    length=1,
                ))
                offset += 1
                buffer = ""

    if buffer:
        return committed, BufferState(
            text=buffer,
            code=suffix_to_code.get(buffer, UNKNOWN_CODE),
            offset=offset,
        )
    return committed, None
