# GoW Ragnarok Script Merger

A full-featured mod merger & manager with a web UI for God of War Ragnarok.

## Why

Multiple GoW Ragnarok mods can't be installed directly — they ship overlapping
files and there's no proper merger. This tool scans your mods, lets you
select/deselect them, resolves file conflicts, and installs/uninstalls the
merged result safely.

## Features (planned)

- **Mod library** — auto-scans `mods/` (folders or zips); new mods appear without code changes
- **Select / deselect** — toggle any mod on/off before merging
- **Merge engine** — unpacks mods, detects same-file conflicts, resolves per file (keep A / keep B / auto-merge for text scripts)
- **Install / uninstall** — applies merged files to the game dir and reverts exactly, via snapshots/backups of originals
- **Conflict dashboard** — preview the merge tree, conflicts highlighted, before anything is written

## Usage

```bash
# coming soon
```

## Layout

```
mods/          # drop your mods here (folders or .zip/.rar/.7z)
merged/        # generated merge output (gitignored)
backups/       # install snapshots (gitignored)
releases/      # versioned, known-good mod packages
```

## Known-good releases

`releases/working-v1/` is the user-tested fallback and must remain unchanged.
Build and validate each new version in a separate candidate folder; only promote
it to a new release after testing, never overwriting the known-good snapshot.
