#!/usr/bin/env python3
"""pll_words.py: what the reporting Game Boy core says about its two PLLs, in words (fes branch claude/pll-start-diag2, fes_pll_diag.v).

A core that runs sends lines "P=xxxxxxxx", which peek.c reads on the kit. For a silent one the shell puts the last lines in the
place of GPI, and the runtime prints one of them when it gives up: "the core has not acknowledged a word, GPI 0x........".

    pll_words.py FILE...               decodes every such word in the files
    pll_words.py "GPI 0x02440008"      or the words themselves
"""
import re
import sys

WORD = r"(?:GPI 0x|P=)[0-9a-f]{8}"
STATES = {0: "waits for its reference", 1: "enable written", 2: "reads N/M", 4: "reads the C words", 5: "ready", 10: "reads the permit", 11: "writes the permit",
          12: "reads the statuses", 13: "clears the statuses", 14: "reads the reset", 15: "sets the reset", 16: "holds the reset", 17: "ends the reset",
          18: "reads the request", 19: "writes the request", 20: "waits for the lock", 23: "reads the permit after", 24: "withdraws the permit", 25: "waits to try the port again",
          31: "NONE"}
STAGES = {0: "resets the first PLL", 1: "waits for the first PLL", 2: "settles", 3: "waits for the second PLL", 4: "locked", 7: "NONE OR SEVERAL"}


def bits(word, high, low):
    return word >> low & (1 << high - low + 1) - 1


def words(p):
    """One line's 31 bits in words."""
    line = bits(p, 30, 29)
    if line == 3:
        return "no line has come"
    if line == 0:
        n = bits(p, 23, 22)
        state = STATES.get(bits(p, 28, 24), f"state {bits(p, 28, 24)}") + {0: "", 1: "", 2: " AND MORE STATES AT ONCE"}.get(n, " ?")
        on = [name for bit, name in ((18, "lock 1"), (17, "lock 2"), (16, "s1_ready"), (15, "init_done"), (14, "lock_timeout"), (13, "clock of PLL 1"), (12, "clk_ram"), (11, "clk_sys"),
                                     (10, "port idle"), (9, "last read all ones")) if bits(p, bit, bit)]
        off = [name for bit, name in ((18, "lock 1"), (17, "lock 2"), (13, "clock of PLL 1"), (12, "clk_ram"), (11, "clk_sys")) if not bits(p, bit, bit)]
        return (f"sequencer: {state}; cascade: {STAGES.get(bits(p, 21, 19), '?')}; on: {', '.join(on) or 'nothing'}; OFF: {', '.join(off) or 'nothing'}; "
                f"{bits(p, 8, 5)}{'+' if bits(p, 8, 5) == 15 else ''} recalibrations; lock 2 rose {bits(p, 4, 2)}{'+' if bits(p, 4, 2) == 7 else ''} times, lock 1 {bits(p, 1, 0)}{'+' if bits(p, 1, 0) == 3 else ''}")
    if line == 1:
        one, two = bits(p, 28, 15), bits(p, 14, 1)
        return (f"lock 1 after {'more than 84' if one == 0x3FFF else format(one * 256 / 50e3, '.3f')} ms, lock 2 after {'more than 1342' if two == 0x3FFF else format(two * 4096 / 50e3, '.1f')} ms, "
                f"reset of PLL 2 {bits(p, 0, 0)}")
    start = bits(p, 14, 0)
    return (f"{bits(p, 28, 21)} reads of all ones; status bits 21 and 7 were {bits(p, 20, 20)} and {bits(p, 19, 19)}, reset {bits(p, 18, 18)}, permit {bits(p, 17, 17)}, "
            f"request {bits(p, 16, 16)}, permit after {bits(p, 15, 15)}; the board's reset was over after {'more than 41' if start == 0x7FFF else format(start * 64 / 50e3, '.3f')} ms")


def decoded(text):
    """The meaning of "P=xxxxxxxx" or of "GPI 0xxxxxxxxx", which has the core's acknowledge as bit 17 between the others."""
    value = int(text[-8:], 16)
    return words(bits(value, 31, 18) << 17 | bits(value, 16, 0) if text.startswith("GPI") else value)


def main(names):
    for name in names:
        for text in [name] if re.fullmatch(WORD, name) else re.findall(WORD, open(name, errors="replace").read()):
            print(text, decoded(text))


if __name__ == "__main__":
    main(sys.argv[1:])
