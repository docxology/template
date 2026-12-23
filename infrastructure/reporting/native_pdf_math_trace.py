"""Make a visual XDV by neutralizing only the recorded source math specials.

The native backend ends its text run at every PDF special. A second backend
invocation on identical shipout data with length-preserving DVI no-ops keeps
the visual reference independent of that rounding. The unmodified stream is
retained and rendered separately for its marked-content identities.
"""

from __future__ import annotations

from collections.abc import Iterator
import math
import time

# Sizes of the fixed-operand DVI commands in the body of an XDV v7 file.
# These include the opcode itself. The variable records are decoded below.
_FIXED = {
    **dict.fromkeys(range(128), 1),  # set_char
    132: 9,
    137: 9,  # set_rule, put_rule
    138: 1,
    139: 45,
    140: 1,
    141: 1,
    142: 1,  # nop, bop, eop, push, pop
    147: 1,
    152: 1,
    161: 1,
    166: 1,  # w0, x0, y0, z0
    **dict.fromkeys(range(171, 235), 1),  # fnt_num
    **{start + delta: delta + 2 for start in (128, 133, 143, 148, 153, 157, 162, 167, 235) for delta in range(4)},
}


def _specials(raw: bytes, deadline: float) -> Iterator[tuple[int, int]]:
    """Walk instruction boundaries. A literal inside text or a font name is never a command."""
    from infrastructure.reporting.native_scientific_reference_reproduction import canonical_xdv

    canonical_xdv(raw)
    cursor = 44  # validated preamble and clock
    stop = len(raw.rstrip(b"\xdf"))
    if stop < 50 or len(raw) - stop < 4 or raw[stop - 1] != 7 or raw[stop - 6] != 249:
        raise ValueError("math trace has no complete XDV trailer")
    post = int.from_bytes(raw[stop - 5 : stop - 1], "big")
    if not cursor < post < stop - 6 or raw[post] != 248:
        raise ValueError("math trace has no bounded XDV body")
    count = 0
    while cursor < post:
        if count % 1024 == 0 and time.monotonic() >= deadline:
            raise TimeoutError("math trace exceeded its original XDV deadline")
        count += 1
        if count > 4_000_000:
            raise ValueError("math trace exceeded its XDV instruction budget")
        op = raw[cursor]
        if op in _FIXED:
            cursor += _FIXED[op]
        elif 239 <= op <= 242:  # xxx1 ... xxx4
            data = cursor + op - 237
            end = data + int.from_bytes(raw[cursor + 1 : data], "big")
            if end > post:
                raise ValueError("truncated XDV special in math trace")
            if raw.startswith(b"pdf:code ", data, end):
                yield cursor, end
            cursor = end
        elif 243 <= op <= 246:  # fnt_def
            lengths = cursor + op - 229
            cursor = lengths + 2 + sum(raw[lengths : lengths + 2])
        elif op == 252:  # native_font_def, optional colour and transformations
            flags = int.from_bytes(raw[cursor + 9 : cursor + 11], "big")
            if flags & ~0x7300 or cursor + 16 > post:
                raise ValueError("unsupported XDV native font record in math trace")
            cursor += 16 + raw[cursor + 11] + 4 * (flags & 0x7200).bit_count()
        elif op in (253, 254):  # glyphs, text_and_glyphs
            cursor += 1
            if op == 254:
                cursor += 2 + 2 * int.from_bytes(raw[cursor : cursor + 2], "big")
            cursor += 6 + 10 * int.from_bytes(raw[cursor + 4 : cursor + 6], "big")
        else:
            raise ValueError(f"unsupported math trace XDV opcode {op}")
    if cursor != post:
        raise ValueError("math trace XDV instruction crosses the postamble")


def math_position_xdv(raw: bytes, mcids: tuple[int, ...], *, deadline: float) -> bytes:
    """Check every begin/end against the AUX shipout order, preserving all offsets."""
    if not math.isfinite(deadline) or time.monotonic() >= deadline:
        raise TimeoutError("math trace requires a live, finite XDV deadline")
    if not 0 < len(mcids) <= 100_000 or not 0 < len(raw) <= 64 * 1024 * 1024:
        raise ValueError("math trace XDV exceeds its bounded occurrence or byte budget")
    if any(type(identity) is not int or not 0 <= identity < 10_000 for identity in mcids):
        raise ValueError("invalid math trace marked-content identity")
    result = bytearray(raw)
    seen = 0
    for start, end in _specials(raw, deadline):
        if seen >= len(mcids) * 2:
            raise ValueError("extra math trace XDV special")
        command = b"pdf:code EMC" if seen % 2 else f"pdf:code /Span <</MCID {mcids[seen // 2]}>> BDC".encode()
        if raw[start:end] != bytes([239, len(command)]) + command:
            raise ValueError("math trace special differs from recorded source shipout")
        result[start:end] = bytes([138]) * (end - start)
        seen += 1
    if seen != 2 * len(mcids):
        raise ValueError("missing math trace XDV special")
    return bytes(result)
