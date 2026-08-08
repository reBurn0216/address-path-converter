#!/usr/bin/env python3
"""Persist and apply equivalent macOS, Windows, and UNC path mappings."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable


CONFIG_VERSION = 1
WINDOWS_ROOT_RE = re.compile(r"^([A-Za-z]):(.*)$")


class PathConverterError(Exception):
    """Base error for expected user-facing failures."""


class ConfigError(PathConverterError):
    """Raised when a mapping configuration is invalid."""


class ConversionError(PathConverterError):
    """Raised when a path cannot be converted."""


@dataclass(frozen=True)
class PathMatch:
    mapping: dict[str, Any]
    source: str
    suffix: str
    trailing_separator: bool
    root_length: int


def default_config_path() -> Path:
    override = os.environ.get("ADRESS_PATH_CONVERTER_CONFIG")
    if override:
        return Path(override).expanduser()

    if os.name == "nt":
        app_data = os.environ.get("APPDATA")
        if app_data:
            return Path(app_data) / "adress-path-converter" / "mappings.json"

    xdg_config = os.environ.get("XDG_CONFIG_HOME")
    if xdg_config:
        return Path(xdg_config).expanduser() / "adress-path-converter" / "mappings.json"

    return Path.home() / ".config" / "adress-path-converter" / "mappings.json"


def strip_wrapping_quotes(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def reject_control_characters(value: str, label: str) -> None:
    if any(ord(char) < 32 for char in value):
        raise ConfigError(f"{label} must not contain control characters")


def normalize_name(value: str) -> str:
    name = value.strip()
    if not name:
        raise ConfigError("mapping name must not be empty")
    reject_control_characters(name, "mapping name")
    return name


def normalize_mac_root(value: str) -> str:
    root = strip_wrapping_quotes(value)
    reject_control_characters(root, "macOS root")
    if not root.startswith("/") or root == "/":
        raise ConfigError("macOS root must be an absolute path below /, such as /Volumes/视频素材")
    if "\\" in root:
        raise ConfigError("macOS root must use forward slashes")
    return root.rstrip("/")


def normalize_windows_root(value: str) -> str:
    root = strip_wrapping_quotes(value).replace("/", "\\")
    reject_control_characters(root, "Windows root")
    match = WINDOWS_ROOT_RE.fullmatch(root)
    if not match:
        raise ConfigError(r"Windows root must be an absolute drive path, such as Z: or C:\Users\name")
    remainder = match.group(2)
    if remainder and not remainder.startswith("\\"):
        raise ConfigError(r"Windows root must be absolute; use C:\folder rather than C:folder")
    parts = [part for part in remainder.split("\\") if part]
    normalized = f"{match.group(1).upper()}:"
    if parts:
        normalized += "\\" + "\\".join(parts)
    return normalized


def normalize_unc_root(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    root = strip_wrapping_quotes(value).replace("/", "\\")
    reject_control_characters(root, "UNC root")
    if not root.startswith("\\\\"):
        raise ConfigError(r"UNC root must start with \\ and include a server and share")
    parts = [part for part in root[2:].split("\\") if part]
    if len(parts) < 2:
        raise ConfigError(r"UNC root must include both server and share, such as \\nas\video")
    return "\\\\" + "\\".join(parts)


def normalize_mapping(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ConfigError("every mapping must be a JSON object")
    allowed = {"name", "mac_root", "windows_root", "unc_root"}
    unknown = set(raw) - allowed
    if unknown:
        raise ConfigError(f"mapping contains unknown fields: {', '.join(sorted(unknown))}")
    missing = {"name", "mac_root", "windows_root"} - set(raw)
    if missing:
        raise ConfigError(f"mapping is missing fields: {', '.join(sorted(missing))}")
    return {
        "name": normalize_name(str(raw["name"])),
        "mac_root": normalize_mac_root(str(raw["mac_root"])),
        "windows_root": normalize_windows_root(str(raw["windows_root"])),
        "unc_root": normalize_unc_root(None if raw.get("unc_root") is None else str(raw["unc_root"])),
    }


def validate_config(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ConfigError("configuration must be a JSON object")
    if set(raw) != {"version", "mappings"}:
        raise ConfigError("configuration must contain only version and mappings")
    if raw["version"] != CONFIG_VERSION:
        raise ConfigError(f"unsupported configuration version: {raw['version']!r}")
    if not isinstance(raw["mappings"], list):
        raise ConfigError("mappings must be a JSON array")

    mappings = [normalize_mapping(item) for item in raw["mappings"]]
    seen: dict[tuple[str, str], str] = {}
    for mapping in mappings:
        roots = {
            "name": mapping["name"],
            "macOS root": mapping["mac_root"],
            "Windows root": mapping["windows_root"],
        }
        if mapping["unc_root"]:
            roots["UNC root"] = mapping["unc_root"]
        for kind, value in roots.items():
            key = (kind, value.casefold())
            if key in seen:
                raise ConfigError(f"duplicate {kind} {value!r} in mappings {seen[key]!r} and {mapping['name']!r}")
            seen[key] = mapping["name"]
    return {"version": CONFIG_VERSION, "mappings": mappings}


def load_config(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"version": CONFIG_VERSION, "mappings": []}
    try:
        with path.open("r", encoding="utf-8") as handle:
            raw = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"invalid JSON in {path}: {exc}") from exc
    except OSError as exc:
        raise ConfigError(f"cannot read {path}: {exc}") from exc
    return validate_config(raw)


def save_config(path: Path, config: dict[str, Any]) -> None:
    normalized = validate_config(config)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                json.dump(normalized, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
            os.replace(temporary_name, path)
        except Exception:
            try:
                os.unlink(temporary_name)
            except OSError:
                pass
            raise
    except OSError as exc:
        raise ConfigError(f"cannot write {path}: {exc}") from exc


def _match_root(value: str, root: str, separator: str) -> tuple[str, bool] | None:
    folded_value = value.casefold()
    folded_root = root.casefold()
    if folded_value == folded_root:
        return "", False
    if not folded_value.startswith(folded_root):
        return None
    boundary = len(root)
    if len(value) <= boundary or value[boundary] != separator:
        return None
    suffix = value[boundary:].lstrip(separator)
    return suffix, value.endswith(separator)


def find_mapping(path: str, mappings: Iterable[dict[str, Any]]) -> PathMatch:
    clean_path = strip_wrapping_quotes(path)
    if not clean_path:
        raise ConversionError("path must not be empty")

    candidates: list[PathMatch] = []
    windows_path = clean_path.replace("/", "\\")
    for mapping in mappings:
        if clean_path.startswith("/"):
            matched = _match_root(clean_path, mapping["mac_root"], "/")
            if matched is not None:
                candidates.append(
                    PathMatch(mapping, "mac", matched[0], matched[1], len(mapping["mac_root"]))
                )

        matched = _match_root(windows_path, mapping["windows_root"], "\\")
        if matched is not None:
            candidates.append(
                PathMatch(mapping, "windows", matched[0], matched[1], len(mapping["windows_root"]))
            )

        if mapping["unc_root"]:
            matched = _match_root(windows_path, mapping["unc_root"], "\\")
            if matched is not None:
                candidates.append(
                    PathMatch(mapping, "unc", matched[0], matched[1], len(mapping["unc_root"]))
                )

    if not candidates:
        roots = []
        for mapping in mappings:
            roots.extend([mapping["mac_root"], mapping["windows_root"]])
            if mapping["unc_root"]:
                roots.append(mapping["unc_root"])
        if not roots:
            raise ConversionError("no mappings are configured; add a path mapping first")
        raise ConversionError(f"path does not match any configured root: {', '.join(roots)}")
    return max(candidates, key=lambda candidate: candidate.root_length)


def _suffix_parts(suffix: str) -> list[str]:
    return [part for part in re.split(r"[\\/]+", suffix) if part]


def render_path(match: PathMatch, target: str) -> str:
    parts = _suffix_parts(match.suffix)
    mapping = match.mapping
    if target == "mac":
        result = mapping["mac_root"]
        if parts:
            result += "/" + "/".join(parts)
            if match.trailing_separator:
                result += "/"
        return result
    if target == "windows":
        result = mapping["windows_root"]
        if not parts:
            return result + "\\" if re.fullmatch(r"[A-Za-z]:", result) else result
        result += "\\"
        if parts:
            result += "\\".join(parts)
            if match.trailing_separator:
                result += "\\"
        return result
    if target == "unc":
        if not mapping["unc_root"]:
            raise ConversionError(f"mapping {mapping['name']!r} has no UNC root")
        result = mapping["unc_root"]
        if parts:
            result += "\\" + "\\".join(parts)
            if match.trailing_separator:
                result += "\\"
        return result
    raise ConversionError(f"unsupported target: {target}")


def convert_path(path: str, mappings: Iterable[dict[str, Any]], target: str = "auto") -> dict[str, str]:
    match = find_mapping(path, mappings)
    resolved_target = target
    if target == "auto":
        resolved_target = "windows" if match.source == "mac" else "mac"
    output = render_path(match, resolved_target)
    return {
        "input": strip_wrapping_quotes(path),
        "output": output,
        "mapping": match.mapping["name"],
        "source": match.source,
        "target": resolved_target,
    }


def command_add(args: argparse.Namespace, config: dict[str, Any], config_path: Path) -> int:
    new_mapping = normalize_mapping(
        {
            "name": args.name,
            "mac_root": args.mac_root,
            "windows_root": args.windows_root,
            "unc_root": args.unc_root,
        }
    )
    existing = next(
        (item for item in config["mappings"] if item["name"].casefold() == new_mapping["name"].casefold()),
        None,
    )
    if existing == new_mapping:
        print(f"Mapping {new_mapping['name']!r} is unchanged.")
        return 0
    if existing and not args.replace:
        raise ConfigError(f"mapping {new_mapping['name']!r} already exists; use --replace to update it")
    mappings = [
        item
        for item in config["mappings"]
        if item["name"].casefold() != new_mapping["name"].casefold()
    ]
    mappings.append(new_mapping)
    save_config(config_path, {"version": CONFIG_VERSION, "mappings": mappings})
    action = "Updated" if existing else "Added"
    print(
        f"{action} mapping {new_mapping['name']!r}: "
        f"{new_mapping['mac_root']} <-> {new_mapping['windows_root']}"
    )
    return 0


def command_list(args: argparse.Namespace, config: dict[str, Any]) -> int:
    if args.json:
        print(json.dumps(config, ensure_ascii=False, indent=2))
        return 0
    if not config["mappings"]:
        print("No mappings configured.")
        return 0
    for mapping in config["mappings"]:
        line = f"{mapping['name']}: {mapping['mac_root']} <-> {mapping['windows_root']}"
        if mapping["unc_root"]:
            line += f" <-> {mapping['unc_root']}"
        print(line)
    return 0


def command_remove(args: argparse.Namespace, config: dict[str, Any], config_path: Path) -> int:
    remaining = [
        item for item in config["mappings"] if item["name"].casefold() != args.name.casefold()
    ]
    if len(remaining) == len(config["mappings"]):
        raise ConfigError(f"mapping {args.name!r} does not exist")
    save_config(config_path, {"version": CONFIG_VERSION, "mappings": remaining})
    print(f"Removed mapping {args.name!r}.")
    return 0


def _collect_paths(positional_paths: list[str]) -> list[str]:
    if positional_paths:
        return positional_paths
    if not sys.stdin.isatty():
        return [line.rstrip("\r\n") for line in sys.stdin if line.rstrip("\r\n")]
    raise ConversionError("provide at least one path or pipe newline-separated paths on stdin")


def command_convert(args: argparse.Namespace, config: dict[str, Any]) -> int:
    paths = _collect_paths(args.paths)
    results = [convert_path(path, config["mappings"], args.to) for path in paths]
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for result in results:
            print(result["output"])
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Convert equivalent paths between macOS roots, Windows roots, and UNC roots."
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=default_config_path(),
        help="mapping JSON path (default: platform user configuration directory)",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    add_parser = subparsers.add_parser("add", help="add or update a path mapping")
    add_parser.add_argument("--name", required=True, help="short mapping name")
    add_parser.add_argument("--mac-root", required=True, help="macOS mount root")
    add_parser.add_argument("--windows-root", required=True, help="absolute Windows drive path root")
    add_parser.add_argument("--unc-root", help="optional UNC root")
    add_parser.add_argument("--replace", action="store_true", help="replace an existing mapping name")

    list_parser = subparsers.add_parser("list", help="list configured mappings")
    list_parser.add_argument("--json", action="store_true", help="emit JSON")

    remove_parser = subparsers.add_parser("remove", help="remove a mapping")
    remove_parser.add_argument("--name", required=True, help="mapping name")

    convert_parser = subparsers.add_parser("convert", help="convert one or more paths")
    convert_parser.add_argument("paths", nargs="*", help="paths to convert; stdin is used when omitted")
    convert_parser.add_argument(
        "--to", choices=("auto", "mac", "windows", "unc"), default="auto", help="target format"
    )
    convert_parser.add_argument("--json", action="store_true", help="emit structured JSON")

    subparsers.add_parser("config-path", help="print the active configuration path")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    config_path = args.config.expanduser()
    try:
        if args.command == "config-path":
            print(config_path)
            return 0
        config = load_config(config_path)
        if args.command == "add":
            return command_add(args, config, config_path)
        if args.command == "list":
            return command_list(args, config)
        if args.command == "remove":
            return command_remove(args, config, config_path)
        if args.command == "convert":
            return command_convert(args, config)
        parser.error(f"unknown command: {args.command}")
    except PathConverterError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
