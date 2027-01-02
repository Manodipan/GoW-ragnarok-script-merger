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
