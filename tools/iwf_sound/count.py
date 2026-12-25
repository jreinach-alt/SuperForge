"""count.py MML...: the length of every channel, in bars, counted from the notation: all must agree."""
import re, sys
TOK = re.compile(r"MP[\d.]+,\d+|MP0|[VvP]s[+-]\d+,\d+|A\d+,\d+,\d+,\d+|@\w+ ?|!\w+ ?|D[+-]?\d+|[VvpEqQKTG]\d+|_[+-]?\d+|K0|P\d+,%\d+|"
                 r"\{[^}]*\}[%\d.]*|[a-g][+-]*[%\d.]*|[rw^][%\d.]*|&|[<>]|o\d|l[%\d.]+|L|\[|\]\d+|\s+")


def ticks(s, zen, subs):
    default, stack, total, loop, i = zen // 4, [], 0, None, 0

    def dur(t):
        if not t.strip("."):
            v = default
        else:
            v = int(t.strip("%.")) if t[0] == "%" else zen // int(t.strip("."))
        d = v
        for _ in range(t.count(".")):
            d //= 2; v += d
        return v
    while i < len(s):
        m = TOK.match(s, i)
        assert m, (s[i - 20:i], s[i:i + 30])
        t, i = m[0].strip(), m.end()
        if not t:
            continue
        if t[0] == "!": total += ticks(subs[t[1:]], zen, subs)[0]
        elif t[0] == "[": stack.append(total)
        elif t[0] == "]": total += (total - stack[-1]) * (int(t[1:]) - 1); stack.pop()
        elif t[0] == "{": total += dur(t.split("}")[1])
        elif t == "L": loop = total
        elif t[0] == "l": default = dur(t[1:])
        elif t[0] == "P" and ",%" in t and t[1].isdigit(): total += int(t.split("%")[1])
        elif t[0] in "abcdefg": total += dur(t[1:].lstrip("+-"))
        elif t[0] in "rw^": total += dur(t[1:])
    return total, loop


def lengths(path):
    zen, subs, chan = 96, {}, {}
    for line in open(path):
        if line.startswith("#ZenLen"): zen = int(line.split()[1])
        elif line[0] == "!": n, t = line[1:].split(None, 1); subs[n] = t
        elif line[0] in "ABCDEFGH" and line[1] == " ": chan[line[0]] = chan.get(line[0], "") + line[2:].strip("\n") + " "
    return zen, {c: ticks(t, zen, subs) for c, t in chan.items()}


if __name__ == "__main__":
    for p in sys.argv[1:]:
        zen, d = lengths(p)
        print(p.split("/")[-1], {c: (n / zen, None if l is None else l / zen) for c, (n, l) in d.items()})
