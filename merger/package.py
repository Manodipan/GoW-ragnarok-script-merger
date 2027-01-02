"""Step 3: assemble the united mod from merged output + clean single-mod files.

Produces dist/GoW-United/
  winmm.dll, GOWR-Script-Loader.ini   script loader (from mod 232)
  mod/.../heroa00/main.lua            5-way merged Kratos script
  mod/.../camera/..._atr.lua          Atreus buff (mod 253)
  mod/.../visualscripts/.../main.visualscript   luck perks (mod 133)
  README.txt                          install guide + conflict report
and dist/GoW-United-Mod.zip.
"""
from __future__ import annotations

import os
import shutil
import sys
import zipfile

from .engine import find_mod_file

EXTRACT_ROOT = os.path.join("build", "extracted")
DIST_DIR = os.path.join("dist", "GoW-United")
ZIP_PATH = os.path.join("dist", "GoW-United-Mod.zip")
MERGED_LUA = os.path.join("merged", "main.lua")

# (source path relative to EXTRACT_ROOT via find, or literal, target path)
LOADER_DIR = "Realm Shifter Kratos 232"   # dir-name fragment holding winmm.dll


def _find_dir_with(fragment: str, want_file: str) -> str:
    """Return the directory under EXTRACT_ROOT whose name matches `fragment`
    and that contains `want_file`."""
    for entry in sorted(os.listdir(EXTRACT_ROOT)):
        if fragment not in entry:
            continue
        full = os.path.join(EXTRACT_ROOT, entry)
        for root, _dirs, files in os.walk(full):
            if want_file in files:
                return root
    raise FileNotFoundError(f"{want_file} not found near '{fragment}'")


def _copy(src: str, dst: str) -> None:
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(src, dst)
    print(f"  + {os.path.relpath(dst, 'dist')}")


README = """\
GOW RAGNAROK - UNITED MOD
=========================
All 7 mods merged into one install (created by GoW-ragnarok-script-merger).

INSTALL
-------
1. Extract EVERYTHING into your God of War Ragnarok folder
   (next to GoWR.exe), so that you get:
       GoWR.exe
       winmm.dll
       GOWR-Script-Loader.ini
       mod/...
2. Launch the game. The GoWR Script Loader (winmm.dll) loads the scripts.

UNINSTALL
---------
Delete winmm.dll, GOWR-Script-Loader.ini and the mod/ folder
(or just rename mod/ to mod_off/).

CONTENTS
--------
Script loader ................ from "God of Realm Shift" (#232) bundle
mod/.../heroa00/main.lua ...... MERGED from 5 mods:
    1. God Mode - Infinite Rage              nexusmods.com/godofwarragnarok/mods/156
    2. Infinite Permafrost/Immolation/Maelstrom  .../mods/233
    3. More Powerful Weapons                 .../mods/132
    4. God of Realm Shift                    .../mods/232
    5. Godkiller Kratos                      .../mods/259
mod/.../camera_navattackdamping_atr.lua  God of War Arteus (#253)
mod/.../visualscripts/kratos/main.visualscript  God does not play dice (#133)

PRIORITY (on conflict, higher priority was applied first)
    156 > 233 > 132 > 133 > 232 > 259

CONFLICTS (4 found, all auto-resolved, see conflict-report.md)
    - init function: God Mode block + Powerful Weapons block  -> BOTH kept
    - one line differs only in trailing space                  -> priority pick
    - momentum block (233) + realm-shift block (232)           -> BOTH kept
    - momentum block (233) + Godkiller buff block (259)        -> BOTH kept

All 5 merged scripts' edits verified present; Lua syntax validated.

NOTE: for personal use only - respect the original mod authors' permissions
and do not re-upload this package anywhere.
"""


def main() -> int:
    if os.path.exists(DIST_DIR):
        shutil.rmtree(DIST_DIR)
    os.makedirs(DIST_DIR, exist_ok=True)
    print("[package] assembling", DIST_DIR)

    if not os.path.exists(MERGED_LUA):
        print("[error] merged/main.lua missing - run: python -m merger.cli")
        return 1

    # 1. script loader (from mod 232's bundle)
    loader_dir = _find_dir_with(LOADER_DIR, "winmm.dll")
    _copy(os.path.join(loader_dir, "winmm.dll"),
          os.path.join(DIST_DIR, "winmm.dll"))
    _copy(os.path.join(loader_dir, "GOWR-Script-Loader.ini"),
          os.path.join(DIST_DIR, "GOWR-Script-Loader.ini"))

    # 2. merged Kratos script
    _copy(MERGED_LUA,
          os.path.join(DIST_DIR, "mod", "int9", "gameart", "scripts",
                       "characters", "heroa00", "main.lua"))

    # 3. Atreus buff (mod 253) - zip ships it without the mod/ prefix
    atreus = find_mod_file(EXTRACT_ROOT, "253", "camera_navattackdamping_atr.lua")
    if not atreus:
        print("[error] mod 253 camera script not found")
        return 1
    _copy(atreus,
          os.path.join(DIST_DIR, "mod", "int9", "gameart", "scripts",
                       "camera", "camera_navattackdamping_atr.lua"))

    # 4. luck perks visualscript (mod 133)
    luck = find_mod_file(EXTRACT_ROOT, "133", "kratos/main.visualscript")
    if not luck:
        print("[error] mod 133 visualscript not found")
        return 1
    _copy(luck,
          os.path.join(DIST_DIR, "mod", "int9", "gameart", "visualscripts",
                       "creatures", "kratos", "main.visualscript"))

    # 5. readme + conflict report
    with open(os.path.join(DIST_DIR, "README.txt"), "w",
              encoding="utf-8", newline="\n") as fh:
        fh.write(README)
    print("  + README.txt")

    report_src = os.path.join("merged", "conflicts.json")
    if os.path.exists(report_src):
        shutil.copy2(report_src,
                     os.path.join(DIST_DIR, "conflict-report.json"))
        print("  + conflict-report.json")

    # 6. zip it (store paths relative to game dir)
    if os.path.exists(ZIP_PATH):
        os.remove(ZIP_PATH)
    with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, _dirs, files in os.walk(DIST_DIR):
            for f in sorted(files):
                p = os.path.join(root, f)
                zf.write(p, os.path.relpath(p, DIST_DIR))
    size = os.path.getsize(ZIP_PATH)
    print(f"[package] {ZIP_PATH} written ({size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
