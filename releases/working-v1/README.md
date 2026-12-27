# Working v1 — known-good fallback

This is the united mod that was confirmed working in God of War Ragnarok with
all seven mods. Keep this folder unchanged as the rollback point.

## Files

- `GoW-United-Mod.zip` — the installable package.
- `install/` — the same package extracted, for inspection and recovery.
- `SHA256SUMS` — checksums for the snapshot.

## Install / restore

Extract `GoW-United-Mod.zip` into the God of War Ragnarok folder, next to
`GoWR.exe`. To restore this version, replace the current mod files with the
contents of this zip (or use the extracted `install/` folder).

## Safe development rule

Do not edit or overwrite this folder. Build and test each new version in a
separate candidate folder. Promote a candidate to a new release only after it
has been validated; `working-v1` remains available for rollback.
