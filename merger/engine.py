"""Merge engine for GoW Ragnarok script mods.

Problem: several mods each ship a full, modified copy of the same script
(e.g. mod/int9/gameart/scripts/characters/heroa00/main.lua).  There is no
vanilla copy available, so we:

  1. Reconstruct a consensus "vanilla" base by majority vote across all
     copies (aligned to a structure anchor that preserves blank lines).
  2. Run a priority-ordered 3-way merge with `git merge-file --diff3`:
     the result starts as the highest-priority copy, then each
     lower-priority mod's changes (vs. base) are merged in.
  3. Resolve each conflict:
       - both sides INSERTED different content at an empty base spot
         -> concatenate (higher priority first): every mod's feature
           survives;
       - both sides REPLACED the same original line
         -> higher priority wins (recorded in the report so a human can
           override later).
"""
from __future__ import annotations

import difflib
import hashlib
import json
import os
import subprocess
import tempfile
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# data types
# ---------------------------------------------------------------------------

@dataclass
class Variant:
    """One mod's copy of a shared file."""
    mod_id: str
    name: str
    path: str
    lines: List[str] = field(default_factory=list)
    had_crlf: bool = False


@dataclass
class Conflict:
    id: str
    context: List[str]            # lines immediately before the conflict
    ours: List[str]               # higher-priority side content
    theirs: List[str]             # lower-priority side content
    base_section: List[str]       # common-ancestor content (diff3)
    ours_mods: List[str]          # mods merged into the ours side so far
    theirs_mod: str               # mod being merged in
    resolution: str = "auto"      # concat | ours | theirs (auto-detected)
    kind: str = "insertion"       # insertion | replacement

    def to_json(self) -> dict:
        return {
            "id": self.id,
            "context": self.context,
            "ours": self.ours,
            "theirs": self.theirs,
            "base": self.base_section,
            "ours_mods": self.ours_mods,
            "theirs_mod": self.theirs_mod,
            "resolution": self.resolution,
            "kind": self.kind,
        }


# ---------------------------------------------------------------------------
# loading / normalization
# ---------------------------------------------------------------------------

def load_variant(path: str, mod_id: str, name: str) -> Variant:
    raw = open(path, "rb").read().decode("utf-8", "replace")
    had_crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")
    if text.endswith("\n"):
        text = text[:-1]
    return Variant(mod_id=mod_id, name=name, path=path,
                   lines=text.split("\n"), had_crlf=had_crlf)


def _is_blank(line: str) -> bool:
    return line.strip() == ""


# ---------------------------------------------------------------------------
# step A: rebuild each variant into the structure anchor's blank-line layout
# ---------------------------------------------------------------------------

def rebuild_in_anchor_structure(variant: Sequence[str],
                                anchor: Sequence[str]) -> List[str]:
    """Re-express `variant` using `anchor`'s line structure.

    Blank-line-only deletions (editors that strip empty lines on save) are
    treated as noise and restored from the anchor; genuine content edits are
    kept as the variant has them.
    """
    sm = difflib.SequenceMatcher(None, list(anchor), list(variant), autojunk=False)
    out: List[str] = []
    for tag, a1, a2, v1, v2 in sm.get_opcodes():
        if tag == "equal":
            out.extend(anchor[a1:a2])
        elif tag in ("insert", "replace"):
            out.extend(variant[v1:v2])
        elif tag == "delete":
            span = anchor[a1:a2]
            if any(not _is_blank(l) for l in span):
                # genuine deletion by the variant: drop the code lines but
                # keep anchor blank lines (pure cosmetics)
                out.extend(l for l in span if _is_blank(l))
            else:
                # blank-only deletion = save-time noise -> restore
                out.extend(span)
    return out


# ---------------------------------------------------------------------------
# step B: consensus base by majority vote
# ---------------------------------------------------------------------------

def consensus_base(anchor: Sequence[str],
                   rebuilt: Sequence[Sequence[str]]) -> List[str]:
    """Majority-vote reconstruction of the original file.

    For every non-blank anchor line, each rebuilt variant is aligned to the
    anchor and votes for the content it has at that position (or ABSENT).
    Plurality wins; ties go to the higher-priority variant (earlier in
    `rebuilt`).  Content that only exists as an insertion in some variants
    never enters the base (insertions are per-mod edits, applied later by
    the 3-way merge).
    """
    aligned_per_variant: List[List[Optional[str]]] = []
    for var in rebuilt:
        sm = difflib.SequenceMatcher(None, list(anchor), list(var), autojunk=False)
        aligned: List[Optional[str]] = [None] * len(anchor)
        for tag, a1, a2, v1, v2 in sm.get_opcodes():
            if tag == "equal":
                for k in range(a2 - a1):
                    aligned[a1 + k] = anchor[a1 + k]
            elif tag == "replace":
                n = min(a2 - a1, v2 - v1)
                for k in range(n):
                    aligned[a1 + k] = var[v1 + k]
                # extra anchor lines stay None (ABSENT); extra variant
                # lines are insertions and are ignored here
            # delete: anchor lines stay None (ABSENT)
            # insert: variant-only lines, ignored for base construction
        aligned_per_variant.append(aligned)

    base: List[str] = []
    for ai, a_line in enumerate(anchor):
        if _is_blank(a_line):
            base.append(a_line)          # anchor blank structure
            continue
        counts: Dict[Optional[str], int] = {}
        first_idx: Dict[Optional[str], int] = {}
        for vi, aligned in enumerate(aligned_per_variant):
            val = aligned[ai]
            if val not in counts:
                counts[val] = 0
                first_idx[val] = vi
            counts[val] += 1
        best = sorted(counts.items(),
                      key=lambda kv: (-kv[1], first_idx[kv[0]]))[0][0]
        if best is not None:             # majority says the line exists
            base.append(best)
        # majority-absent -> the line is not part of the original
    return base


# ---------------------------------------------------------------------------
# step C: priority-ordered 3-way merge via git merge-file
# ---------------------------------------------------------------------------

def _write_lines(path: str, lines: Sequence[str]) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")


def git_merge_file(ours: Sequence[str], base: Sequence[str],
                   theirs: Sequence[str],
                   labels: Tuple[str, str, str] = ("ours", "base", "theirs")
                   ) -> List[str]:
    """3-way merge (--diff3). Returns output lines WITH conflict markers."""
    with tempfile.TemporaryDirectory() as tmp:
        p_ours = os.path.join(tmp, "ours")
        p_base = os.path.join(tmp, "base")
        p_theirs = os.path.join(tmp, "theirs")
        _write_lines(p_ours, ours)
        _write_lines(p_base, base)
        _write_lines(p_theirs, theirs)
        proc = subprocess.run(
            ["git", "merge-file", "-p", "--diff3",
             "-L", labels[0], "-L", labels[1], "-L", labels[2],
             p_ours, p_base, p_theirs],
            capture_output=True,
        )
    if proc.returncode < 0:
        raise RuntimeError("git merge-file failed: "
                           + proc.stderr.decode("utf-8", "replace"))
    text = proc.stdout.decode("utf-8", "replace")
    if text.endswith("\n"):
        text = text[:-1]
    return text.split("\n") if text else []


def _conflict_id(ours: List[str], theirs: List[str], theirs_mod: str) -> str:
    return hashlib.sha1(
        ("\x00".join(ours) + "\x01" + "\x00".join(theirs) + "\x02"
         + theirs_mod).encode("utf-8")
    ).hexdigest()[:12]


def resolve_conflict(ours: List[str], base_section: List[str],
                     theirs: List[str], mode: str) -> Tuple[List[str], str]:
    """Apply a resolution mode.

    mode 'auto':
      - base blank/empty -> pure insertion on both sides -> concat
        (ours first = higher priority first): both features survive;
      - base has real content -> genuine replacement -> ours (priority).
    """
    if mode in (None, "", "auto"):
        base_is_empty = all(_is_blank(l) for l in base_section)
        mode = "concat" if base_is_empty else "ours"
    if mode == "concat":
        return ours + theirs, "concat"
    if mode == "theirs":
        return theirs, "theirs"
    return ours, "ours"


def parse_and_resolve(marker_lines: List[str], theirs_mod: str,
                      ours_mods: List[str],
                      resolutions: Dict[str, str]
                      ) -> Tuple[List[str], List[Conflict]]:
    """Replace conflict blocks with their resolved content."""
    out: List[str] = []
    conflicts: List[Conflict] = []
    i = 0
    n = len(marker_lines)
    while i < n:
        line = marker_lines[i]
        if not line.startswith("<<<<<<<"):
            out.append(line)
            i += 1
            continue

        ours: List[str] = []
        i += 1
        while i < n and not marker_lines[i].startswith("|||||||") \
                and not marker_lines[i].startswith("======="):
            ours.append(marker_lines[i])
            i += 1
        base_section: List[str] = []
        if i < n and marker_lines[i].startswith("|||||||"):
            i += 1
            while i < n and not marker_lines[i].startswith("======="):
                base_section.append(marker_lines[i])
                i += 1
        if i < n and marker_lines[i].startswith("======="):
            i += 1
        theirs: List[str] = []
        while i < n and not marker_lines[i].startswith(">>>>>>>"):
            theirs.append(marker_lines[i])
            i += 1
        if i < n:
            i += 1                          # skip >>>>>>>

        cid = _conflict_id(ours, theirs, theirs_mod)
        mode = resolutions.get(cid, "auto")
        resolved, applied = resolve_conflict(ours, base_section, theirs, mode)
        out.extend(resolved)
        conflicts.append(Conflict(
            id=cid,
            context=[],                     # filled after the full merge
            ours=ours,
            theirs=theirs,
            base_section=base_section,
            ours_mods=list(ours_mods),
            theirs_mod=theirs_mod,
            resolution=applied,
            kind="insertion" if all(_is_blank(l) for l in base_section)
                 else "replacement",
        ))
    return out, conflicts


def merge_variants(variants: List[Variant],
                   resolutions: Optional[Dict[str, str]] = None
                   ) -> Tuple[List[str], List[str], List[Conflict]]:
    """Merge copies of one file in priority order.

    Returns (merged_lines, base_lines, conflicts).
    Variants must be ordered highest priority first.
    `resolutions` optionally maps conflict id -> "concat"|"ours"|"theirs".
    """
    resolutions = resolutions or {}
    if not variants:
        raise ValueError("no variants")
    if len(variants) == 1:
        return list(variants[0].lines), list(variants[0].lines), []

    # structure anchor: the copy with the most blank lines preserves layout
    anchor = max((v.lines for v in variants),
                 key=lambda ls: sum(1 for l in ls if _is_blank(l)))

    rebuilt = [rebuild_in_anchor_structure(v.lines, anchor) for v in variants]
    base = consensus_base(anchor, rebuilt)

    merged = list(rebuilt[0])
    conflicts: List[Conflict] = []
    for k in range(1, len(rebuilt)):
        ours_mods = [v.name for v in variants[:k]]
        theirs_mod = variants[k].name
        marker_lines = git_merge_file(
            merged, base, rebuilt[k],
            labels=(f"merged({','.join(v.mod_id for v in variants[:k])})",
                    "base",
                    variants[k].mod_id),
        )
        merged, step_conflicts = parse_and_resolve(
            marker_lines, theirs_mod, ours_mods, resolutions)
        conflicts.extend(step_conflicts)

    _attach_context(merged, conflicts)
    return merged, base, conflicts


# attach context: locate each conflict's ours block in the final merge
def _attach_context(merged: List[str], conflicts: List[Conflict]) -> None:
    used = set()
    for c in conflicts:
        if not c.ours:
            continue
        for idx, line in enumerate(merged):
            if line != c.ours[0] or idx in used:
                continue
            if all(idx + j < len(merged) and merged[idx + j] == c.ours[j]
                   for j in range(len(c.ours))):
                used.add(idx)
                c.context = merged[max(0, idx - 5):idx]
                break


# ---------------------------------------------------------------------------
# edit-survival report: did each mod's changes make it into the merged file?
# ---------------------------------------------------------------------------

def edit_lines(base: Sequence[str], variant: Sequence[str]) -> List[str]:
    """Lines the variant adds/replaces relative to base (its 'edits')."""
    sm = difflib.SequenceMatcher(None, list(base), list(variant), autojunk=False)
    edits: List[str] = []
    for tag, _a1, _a2, v1, v2 in sm.get_opcodes():
        if tag in ("insert", "replace"):
            edits.extend(variant[v1:v2])
    return edits


def survival_report(base: Sequence[str], variants: List[Variant],
                    merged: Sequence[str]) -> Dict[str, dict]:
    merged_set = set(merged)
    report = {}
    for v in variants:
        edits = edit_lines(base, v.lines)
        uniq = [l for l in dict.fromkeys(edits) if l.strip()]
        missing = [l for l in uniq if l not in merged_set]
        report[v.mod_id] = {
            "name": v.name,
            "edit_lines": len(uniq),
            "survived": len(uniq) - len(missing),
            "overridden": missing,
        }
    return report


# ---------------------------------------------------------------------------
# file discovery helper
# ---------------------------------------------------------------------------

def find_mod_file(extract_root: str, mod_id: str, suffix: str) -> Optional[str]:
    """Locate a file (suffix like 'heroa00/main.lua') under a mod's extract dir."""
    for entry in sorted(os.listdir(extract_root)):
        if mod_id not in entry:
            continue
        full = os.path.join(extract_root, entry)
        if not os.path.isdir(full):
            continue
        for root, _dirs, files in os.walk(full):
            for f in files:
                p = os.path.join(root, f)
                if p.replace("\\", "/").endswith(suffix):
                    return p
    return None
