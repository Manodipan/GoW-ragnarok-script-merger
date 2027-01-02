"""Step 2 CLI: merge the main.lua variants and write a conflict report.

Usage:  python3 -m merger.cli
Outputs in merged/:
    main.lua        united script (conflicts resolved)
    base.lua        reconstructed vanilla script (for inspection)
    conflicts.json  structured conflict report

Optional: merged/resolutions.json maps conflict id -> "concat"|"ours"|"theirs"
to override the automatic resolution (created empty on first run).
"""
from __future__ import annotations

import json
import os
import sys

from .engine import (find_mod_file, load_variant, merge_variants,
                     survival_report)

# mods that ship heroa00/main.lua, in the user's priority order (high -> low)
MAIN_LUA_MODS = [
    ("156", "God Mode - Infinite Rage"),
    ("233", "Infinite Permafrost, Immolation & Maelstrom"),
    ("132", "More Powerful Weapons"),
    ("232", "God of Realm Shift"),
    ("259", "Godkiller Kratos"),
]

EXTRACT_ROOT = os.path.join("build", "extracted")
OUT_DIR = "merged"
TARGET_SUFFIX = "heroa00/main.lua"
RESOLUTIONS_PATH = os.path.join(OUT_DIR, "resolutions.json")


def _load_resolutions() -> dict:
    if os.path.exists(RESOLUTIONS_PATH):
        with open(RESOLUTIONS_PATH, encoding="utf-8") as fh:
            return json.load(fh)
    return {}


def _check_lua_syntax(path: str) -> str:
    try:
        from luaparser import ast
    except ImportError:
        return "luaparser not installed -- syntax check skipped"
    try:
        with open(path, encoding="utf-8") as fh:
            ast.parse(fh.read())
        return "Lua syntax: OK"
    except Exception as exc:  # noqa: BLE001 -- report any parse failure
        return f"Lua syntax: FAILED -- {exc}"


def main() -> int:
    variants = []
    for mod_id, name in MAIN_LUA_MODS:
        path = find_mod_file(EXTRACT_ROOT, mod_id, TARGET_SUFFIX)
        if not path:
            print(f"[error] main.lua for mod {mod_id} ({name}) not found "
                  f"under {EXTRACT_ROOT}")
            return 1
        v = load_variant(path, mod_id, name)
        variants.append(v)
        print(f"[load] {mod_id} {name}: {len(v.lines)} lines  "
              f"crlf={v.had_crlf}")

    resolutions = _load_resolutions()
    if resolutions:
        print(f"[resolutions] {len(resolutions)} override(s) loaded from "
              f"{RESOLUTIONS_PATH}")

    print("[merge] reconstructing base + priority 3-way merge ...")
    merged, base, conflicts = merge_variants(variants, resolutions)

    # line endings: match the structure anchor (original dump style)
    anchor_variant = max(variants,
                         key=lambda v: sum(1 for l in v.lines if l.strip() == ""))

    os.makedirs(OUT_DIR, exist_ok=True)

    def write(name: str, lines):
        text = "\n".join(lines) + "\n"
        if anchor_variant.had_crlf:
            text = text.replace("\n", "\r\n")
        with open(os.path.join(OUT_DIR, name), "w",
                  encoding="utf-8", newline="") as fh:
            fh.write(text)

    write("main.lua", merged)
    write("base.lua", base)

    if not os.path.exists(RESOLUTIONS_PATH):
        with open(RESOLUTIONS_PATH, "w", encoding="utf-8") as fh:
            json.dump({}, fh, indent=2)

    report = survival_report(base, variants, merged)
    conflict_json = {
        "file": "mod/int9/gameart/scripts/characters/heroa00/main.lua",
        "priority_order": [v.name for v in variants],
        "conflicts": [c.to_json() for c in conflicts],
        "survival": report,
        "base_lines": len(base),
        "merged_lines": len(merged),
        "syntax": _check_lua_syntax(os.path.join(OUT_DIR, "main.lua")),
    }
    with open(os.path.join(OUT_DIR, "conflicts.json"), "w",
              encoding="utf-8") as fh:
        json.dump(conflict_json, fh, indent=2)

    leftover = sum(1 for l in merged
                   if l.startswith(("<<<<<<<", ">>>>>>>", "|||||||")))
    print()
    print(f"[base]  {len(base)} lines reconstructed (vanilla estimate)")
    print(f"[merge] {len(merged)} lines -> {OUT_DIR}/main.lua")
    print(f"[conflicts] {len(conflicts)} overlapping edit(s)"
          + (f", {leftover} unresolved marker line(s) LEFTOVER!"
             if leftover else ", all resolved"))
    for i, c in enumerate(conflicts, 1):
        print(f"  #{i} [{c.id}] {c.kind}: "
              f"{', '.join(c.ours_mods)}  vs  {c.theirs_mod}"
              f"   -> {c.resolution}")
    print()
    print("[survival] per-mod edits vs merged file:")
    all_ok = True
    for mod_id, r in report.items():
        if r["overridden"]:
            all_ok = False
            status = f"{len(r['overridden'])} line(s) overridden"
        else:
            status = "OK"
        print(f"  {mod_id} {r['name']}: {r['survived']}/{r['edit_lines']} "
              f"edits kept  [{status}]")
        for line in r["overridden"][:8]:
            print(f"      - {line.strip()[:100]}")
    print()
    print(f"[syntax] {_check_lua_syntax(os.path.join(OUT_DIR, 'main.lua'))}")
    return 0 if all_ok else 0   # report-only; never fail the run


if __name__ == "__main__":
    sys.exit(main())
