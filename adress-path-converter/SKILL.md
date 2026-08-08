---
name: adress-path-converter
description: Record persistent root mappings and convert equivalent paths between macOS, Windows drive-letter paths, and UNC shares. Use when users mention cross-platform file paths, shared project or media paths, local folders, external disks, cloud-drive folders, NAS/network drives, /Users or /Volumes paths, Windows drive letters, UNC paths, mapping management, or batch path conversion.
---

# Adress Path Converter

Use the bundled Python script for every mapping or conversion. Do not convert paths by manually replacing slashes because the configured root must also be mapped.

## Workflow

1. Resolve `<skill-root>` to this skill directory and use `<skill-root>/scripts/adress_path_converter.py`.
2. Run `list` before the first conversion when mapping availability is unknown.
3. If no matching mapping exists, ask for the equivalent macOS and Windows roots. Accept a bare drive such as `Z:` or a directory such as `C:\Users\name\Project`. Derive a short mapping name from the final root component when the user does not provide one. Never invent a root.
4. Save the mapping with `add`, then run `convert` and return the script output verbatim as the converted path.
5. For several paths, pass all paths to one `convert` command. Preserve the output order.

## Commands

Use Python 3 and quote every path argument.

```bash
python3 <skill-root>/scripts/adress_path_converter.py list

python3 <skill-root>/scripts/adress_path_converter.py add \
  --name "video-share" \
  --mac-root "/Volumes/视频素材" \
  --windows-root "Z:"

python3 <skill-root>/scripts/adress_path_converter.py convert \
  "/Volumes/视频素材/项目 A/成片/01.mp4"

python3 <skill-root>/scripts/adress_path_converter.py convert \
  'Z:\项目 A\成片\01.mp4'

python3 <skill-root>/scripts/adress_path_converter.py add \
  --name "local-project" \
  --mac-root "/Users/me/Projects/Project A" \
  --windows-root 'C:\Users\me\Projects\Project A'

python3 <skill-root>/scripts/adress_path_converter.py remove --name "video-share"
```

Add `--unc-root '\\server\share'` when the team also uses UNC paths. Use `convert --to mac|windows|unc` only when the user requests a specific target; otherwise let the script infer the opposite platform. Put the global `--config <file>` option before the subcommand only when using a shared or temporary configuration file.

## Behavior

- Store mappings outside the skill so reinstalling or updating the skill does not erase them. Run `config-path` to show the active file.
- Treat configured roots case-insensitively, require a path-segment boundary, and choose the longest matching root.
- Preserve the relative path text, including Chinese characters, spaces, dots, and trailing directory separators; emit `/` for macOS and `\` for Windows/UNC.
- Do not require the source path to exist. This permits converting a teammate's local, external-disk, cloud-drive, or network path on another operating system.
- When conversion fails, run `list`, explain which roots are configured, and request the missing mapping. Do not silently return the original path.
- Convert path text only. Do not claim to synchronize file contents, and do not open, move, rename, copy, or delete files unless the user explicitly requests that separate action.
