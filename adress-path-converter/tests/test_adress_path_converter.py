from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))

import adress_path_converter as converter  # noqa: E402


class AdressPathConverterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.mappings = [
            {
                "name": "video-share",
                "mac_root": "/Volumes/视频素材",
                "windows_root": "Z:",
                "unc_root": r"\\server\video",
            }
        ]

    def test_mac_to_windows(self) -> None:
        result = converter.convert_path(
            "/Volumes/视频素材/项目 A/成片/01.mp4", self.mappings
        )
        self.assertEqual(result["output"], r"Z:\项目 A\成片\01.mp4")
        self.assertEqual(result["source"], "mac")

    def test_windows_to_mac_with_either_separator(self) -> None:
        backslash = converter.convert_path(r"z:\项目 A\成片\01.mp4", self.mappings)
        slash = converter.convert_path("Z:/项目 A/成片/01.mp4", self.mappings)
        expected = "/Volumes/视频素材/项目 A/成片/01.mp4"
        self.assertEqual(backslash["output"], expected)
        self.assertEqual(slash["output"], expected)

    def test_unc_to_mac_and_mac_to_unc(self) -> None:
        to_mac = converter.convert_path(r"\\SERVER\VIDEO\项目\素材.mov", self.mappings)
        to_unc = converter.convert_path(
            "/Volumes/视频素材/项目/素材.mov", self.mappings, "unc"
        )
        self.assertEqual(to_mac["output"], "/Volumes/视频素材/项目/素材.mov")
        self.assertEqual(to_unc["output"], r"\\server\video\项目\素材.mov")

    def test_quotes_and_trailing_separator(self) -> None:
        result = converter.convert_path("'/Volumes/视频素材/项目 A/'", self.mappings)
        self.assertEqual(result["output"], "Z:\\项目 A\\")

    def test_root_only_conversion(self) -> None:
        self.assertEqual(
            converter.convert_path("/Volumes/视频素材", self.mappings)["output"], "Z:\\"
        )
        self.assertEqual(
            converter.convert_path("Z:\\", self.mappings)["output"], "/Volumes/视频素材"
        )

    def test_arbitrary_local_directory_roots(self) -> None:
        mappings = [
            {
                "name": "local-project",
                "mac_root": "/Users/editor/Projects/Project A",
                "windows_root": r"C:\Users\editor\Projects\Project A",
                "unc_root": None,
            }
        ]
        to_windows = converter.convert_path(
            "/Users/editor/Projects/Project A/素材/片段.mov", mappings
        )
        to_mac = converter.convert_path(
            r"C:\Users\editor\Projects\Project A\素材\片段.mov", mappings
        )
        self.assertEqual(
            to_windows["output"], r"C:\Users\editor\Projects\Project A\素材\片段.mov"
        )
        self.assertEqual(to_mac["output"], "/Users/editor/Projects/Project A/素材/片段.mov")

    def test_path_segment_boundary_is_required(self) -> None:
        with self.assertRaises(converter.ConversionError):
            converter.convert_path("/Volumes/视频素材-old/file.mov", self.mappings)

    def test_longest_matching_root_wins(self) -> None:
        mappings = self.mappings + [
            {
                "name": "project-share",
                "mac_root": "/Volumes/视频素材/项目 A",
                "windows_root": "Y:",
                "unc_root": None,
            }
        ]
        result = converter.convert_path("/Volumes/视频素材/项目 A/成片.mov", mappings)
        self.assertEqual(result["output"], r"Y:\成片.mov")
        self.assertEqual(result["mapping"], "project-share")

    def test_config_round_trip_preserves_unicode(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nested" / "mappings.json"
            config = {"version": 1, "mappings": self.mappings}
            converter.save_config(path, config)
            self.assertEqual(converter.load_config(path), config)
            self.assertIn("视频素材", path.read_text(encoding="utf-8"))

    def test_duplicate_roots_are_rejected(self) -> None:
        config = {
            "version": 1,
            "mappings": self.mappings
            + [
                {
                    "name": "duplicate",
                    "mac_root": "/volumes/视频素材",
                    "windows_root": "Y:",
                    "unc_root": None,
                }
            ],
        }
        with self.assertRaises(converter.ConfigError):
            converter.validate_config(config)

    def test_cli_add_list_convert_remove(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config_path = Path(directory) / "mappings.json"
            output = io.StringIO()
            with redirect_stdout(output):
                exit_code = converter.main(
                    [
                        "--config",
                        str(config_path),
                        "add",
                        "--name",
                        "video-share",
                        "--mac-root",
                        "/Volumes/视频素材",
                        "--windows-root",
                        "Z:",
                    ]
                )
            self.assertEqual(exit_code, 0)

            output = io.StringIO()
            with redirect_stdout(output):
                exit_code = converter.main(
                    [
                        "--config",
                        str(config_path),
                        "convert",
                        "/Volumes/视频素材/项目/素材.mov",
                    ]
                )
            self.assertEqual(exit_code, 0)
            self.assertEqual(output.getvalue().strip(), r"Z:\项目\素材.mov")

            output = io.StringIO()
            with redirect_stdout(output):
                exit_code = converter.main(
                    ["--config", str(config_path), "list", "--json"]
                )
            self.assertEqual(exit_code, 0)
            self.assertEqual(json.loads(output.getvalue())["mappings"][0]["name"], "video-share")

            with redirect_stdout(io.StringIO()):
                exit_code = converter.main(
                    ["--config", str(config_path), "remove", "--name", "video-share"]
                )
            self.assertEqual(exit_code, 0)
            self.assertEqual(converter.load_config(config_path)["mappings"], [])

    def test_cli_reports_unmapped_path(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            error = io.StringIO()
            with redirect_stderr(error):
                exit_code = converter.main(
                    ["--config", str(Path(directory) / "missing.json"), "convert", "/unknown/file"]
                )
            self.assertEqual(exit_code, 2)
            self.assertIn("no mappings are configured", error.getvalue())


if __name__ == "__main__":
    unittest.main()
