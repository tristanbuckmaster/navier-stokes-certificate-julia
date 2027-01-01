#!/usr/bin/env python3
"""Write the numbers of status/stages.toml into README.md and STATUS.md.

    python3 status/make_status.py           write both pages
    python3 status/make_status.py --check   write nothing; exit code 1 if a page is not up to date

Python 3.11 or later, standard library only, no network. A page is changed only between a pair of lines

    <!-- BEGIN name -->      and      <!-- END name -->

(inside a quotation each of the two lines starts with "> ").

The program refuses (exit code 2, nothing written) if a sum does not agree, if the state of a stage does not
fit its numbers, or if a marker is missing, repeated or unknown.
"""
import re
import sys
from pathlib import Path

try:
    import tomllib
except ImportError:
    sys.exit("make_status.py needs Python 3.11 or later (module tomllib)")

ROOT = Path(__file__).resolve().parent.parent
STATES = ("complete", "partly complete", "computation in progress", "implemented, not yet run", "no program yet")
IDS = ["1 to 3"] + [str(n) for n in range(4, 15)]


class Refused(Exception):
    pass


def need(ok, text):
    if not ok:
        raise Refused(text)


def count(table, key, where):
    n = table.get(key)
    need(type(n) is int and n >= 0, f"{where}: `{key}` must be an integer >= 0")
    return n


def only(table, keys, where):
    need(set(table) <= set(keys), f"{where}: unknown key {sorted(set(table) - set(keys))}")


def load(path):
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    only(data, ("date", "conditions", "proved", "stage"), "head")
    need(isinstance(data.get("date"), str) and data["date"], "head: `date` is missing")
    total, proved = count(data, "conditions", "head"), count(data, "proved", "head")
    stages = data.get("stage", [])
    need([s.get("id") for s in stages] == IDS, f"the stages must be {IDS}, in this order")
    for s in stages:
        where = f"stage {s['id']}"
        only(s, ("id", "name", "state", "part"), where)
        need(s.get("name"), f"{where}: `name` is missing")
        need(s.get("state") in STATES, f"{where}: unknown state {s.get('state')!r}")
        need(s.get("part"), f"{where}: no parts")
        for p in s["part"]:
            only(p, ("name", "conditions", "proved", "trial"), where)
            need(p.get("name"), f"{where}: a part has no name")
            n, k = count(p, "conditions", where), count(p, "proved", where)
            need(k <= n, f"{where}, {p['name']}: more proved than conditions")
            if "trial" in p:
                need(count(p, "trial", where) <= n, f"{where}, {p['name']}: trial larger than conditions")
        s["conditions"] = sum(p["conditions"] for p in s["part"])
        s["proved"] = sum(p["proved"] for p in s["part"])
        need(s["conditions"] > 0, f"{where}: no conditions")
        fits = {"complete": s["proved"] == s["conditions"],
                "partly complete": 0 < s["proved"] < s["conditions"]}.get(s["state"], s["proved"] == 0)
        need(fits, f"{where}: state {s['state']!r} does not fit {s['proved']} of {s['conditions']}")
    for key, stated in (("conditions", total), ("proved", proved)):
        found = sum(s[key] for s in stages)
        need(found == stated, f"the stages give {found} {key}, the head states {stated}")
    return data


def heading(s):
    return f"Stage {s['id']}: {s['name']}" if " " not in s["id"] \
        else f"Stages {s['id']}: {s['name']}"


def anchor(text):
    """The anchor that GitHub makes from a heading."""
    return re.sub(r"[^\w\- ]", "", text.lower()).replace(" ", "-")


def stage_table(data):
    out = ["| stage | content | status | proved / total |", "|---|---|---|---:|"]
    for s in data["stage"]:
        link = f"[{s['name']}](STATUS.md#{anchor(heading(s))})"
        out.append(f"| {s['id']} | {link} | {s['state']} | {s['proved']} / {s['conditions']} |")
    out.append(f"| | **all** | | **{data['proved']} / {data['conditions']}** |")
    return out


def names(ids):
    """'1 to 3', '4', '5' -> '1 to 5'; runs of numbers are joined."""
    runs = []
    for i in ids:
        a, b = (int(x) for x in (i.split(" to ") * 2)[:2]) if " to " in i else (int(i), int(i))
        if runs and runs[-1][1] + 1 == a:
            runs[-1][1] = b
        else:
            runs.append([a, b])
    words = [w for a, b in runs for w in ([str(a)] if a == b else [str(a), str(b)] if b == a + 1 else [f"{a} to {b}"])]
    text = words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]
    return text, len(runs) == 1 and runs[0][0] == runs[0][1]


def summary(data):
    n, k = data["conditions"], data["proved"]
    parts = [f"State of {data['date']}: **{k} of {n} conditions** ({min(round(100 * k / n), 99 if k < n else 100)} %) are proved on the data of the "
             "certificate."]
    numbered = data["stage"]
    for test, verb in ((lambda s: s["state"] == "complete", "complete"),
                       (lambda s: s["state"] == "partly complete", "partly complete")):
        ids = [s["id"] for s in numbered if test(s)]
        if ids:
            text, single = names(ids)
            parts.append(f"{'Stage' if single else 'Stages'} {text} {'is' if single else 'are'} {verb}.")
    ids = [s["id"] for s in numbered if s["proved"] == 0]
    if ids:
        text, single = names(ids)
        parts.append(f"No condition of {'stage' if single else 'stages'} {text} is proved.")
    return [" ".join(parts)]


def section(s):
    out = [f"**Status: {s['state']}. Proved: {s['proved']} of {s['conditions']}.**"]
    if len(s["part"]) > 1 or any("trial" in p for p in s["part"]):
        out += ["", "| part | conditions | proved | held in a trial (not counted) |", "|---|---:|---:|---:|"]
        for p in s["part"]:
            done = p["proved"] == p["conditions"]
            trial = p.get("trial", "" if done else "none recorded")
            out.append(f"| {p['name']} | {p['conditions']} | {p['proved']} | {trial} |")
    return out


def fill(name, text, blocks):
    found = re.findall(r"^(?:> )?<!-- (BEGIN|END) (.+?) -->$", text, flags=re.M)
    present = [b for w, b in found if w == "BEGIN"]
    need(found == [(w, b) for b in present for w in ("BEGIN", "END")], f"{name}: the markers are not in pairs")
    need(sorted(present) == sorted(blocks), f"{name}: markers {present}, expected {list(blocks)}")
    for b, lines in blocks.items():
        pattern = rf"^((?:> )?)<!-- BEGIN {re.escape(b)} -->\n.*?^(?:> )?<!-- END {re.escape(b)} -->$"
        text = re.sub(pattern, lambda m: "\n".join(
            [f"{m[1]}<!-- BEGIN {b} -->", *(m[1] + line for line in lines), f"{m[1]}<!-- END {b} -->"]),
            text, flags=re.M | re.S)
    return text


def main(args):
    need(args in ([], ["--check"]), "usage: make_status.py [--check]")
    data = load(ROOT / "status" / "stages.toml")
    pages = {
        "README.md": {"summary": summary(data), "stages": stage_table(data)},
        "STATUS.md": {"summary": summary(data), "stages": stage_table(data)}
        | {f"stage {s['id']}": section(s) for s in data["stage"]},
    }
    new = {}
    for name, blocks in pages.items():
        old = (ROOT / name).read_text(encoding="utf-8")
        text = fill(name, old, blocks)
        if name == "STATUS.md":
            for s in data["stage"]:
                need(f"\n### {heading(s)}\n" in text, f"{name}: no heading '### {heading(s)}'")
        if text != old:
            new[name] = text
    if args:
        for name in new:
            print(f"{name} is not up to date")
        return 1 if new else 0
    for name, text in new.items():
        (ROOT / name).write_text(text, encoding="utf-8")
    print(f"{data['proved']} of {data['conditions']} conditions; changed: {', '.join(new) or 'nothing'}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (Refused, OSError, tomllib.TOMLDecodeError) as e:
        print(f"refused: {e}", file=sys.stderr)
        sys.exit(2)
