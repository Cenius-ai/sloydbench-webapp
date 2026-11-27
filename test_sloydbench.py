"""Unit and end-to-end tests for SloydBench.

Run with either of:

    python3 -m unittest -q
    pytest -q

Every CLI test drives the real script in a subprocess with SLOYDBENCH_HOME
pointed at a throwaway directory, so nothing touches the developer's own store.
"""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import sloydbench  # path set above

SCRIPT = str(Path(sloydbench.__file__).resolve())
OAK = "Oak (European)"


class TempHome(unittest.TestCase):
    """Each test gets an empty $SLOYDBENCH_HOME."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.home = Path(self._tmp.name) / "store"
        self.addCleanup(self._tmp.cleanup)

    def run_cli(self, *args: str, home: Path | None = None) -> subprocess.CompletedProcess:
        env = {"SLOYDBENCH_HOME": str(home or self.home), "PATH": "/usr/bin:/bin"}
        return subprocess.run(
            [sys.executable, SCRIPT, *args],
            capture_output=True,
            text=True,
            input="",
            env={**env, "HOME": str(self.home.parent)},
            timeout=60,
        )

    def logs_file(self) -> Path:
        return self.home / "logs.json"

    def read_logs(self) -> dict:
        return json.loads(self.logs_file().read_text(encoding="utf-8"))


class CanonicalisationTests(unittest.TestCase):
    def test_ampersand_becomes_the_word_and(self) -> None:
        self.assertEqual(sloydbench.canonical_key("M&T"), "m and t")

    def test_punctuation_case_and_spacing_collapse(self) -> None:
        self.assertEqual(sloydbench.canonical_key("  Mortice-&-Tenon. "), "mortice and tenon")
        self.assertEqual(sloydbench.canonical_key("mortise/tenon"), "mortise tenon")
        self.assertEqual(sloydbench.canonical_key("HALF_LAP"), "half lap")

    def test_m_and_t_resolves_to_mortise_and_tenon(self) -> None:
        for spelling in ("M&T", "m and t", "Mortise and tenon", "mortise-and-tenon", "TENON"):
            joint = sloydbench.lookup_joint(spelling)
            self.assertIsNotNone(joint, spelling)
            self.assertEqual(joint["name"], "Mortise and tenon")

    def test_alias_lookup_is_shared_by_the_table_and_the_log(self) -> None:
        self.assertEqual(
            sloydbench.resolve_joint_names(["M&T", "mortise and tenon", "Dovetail"]),
            ["Mortise and tenon", "Dovetail"],
        )
        self.assertEqual(
            sloydbench.resolve_joint_names(["M&T,dovetail", "HALF LAP"]),
            ["Mortise and tenon", "Dovetail", "Half-lap"],
        )

    def test_unknown_joint_reports_a_suggestion_and_exit_two(self) -> None:
        with self.assertRaises(sloydbench.SloydError) as caught:
            sloydbench.resolve_joint_names(["doovetail"])
        error = caught.exception
        self.assertEqual(error.code, "UNKNOWN_JOINT")
        self.assertEqual(error.exit_code, 2)
        self.assertIn("Dovetail", error.context["suggestions"])

    def test_every_builtin_joint_has_a_description_and_ten_rows(self) -> None:
        self.assertEqual(len(sloydbench.JOINTS), 10)
        for joint in sloydbench.JOINTS:
            self.assertTrue(joint["description"])
            self.assertTrue(joint["green_suitability"])


class ShrinkageMathTests(unittest.TestCase):
    def test_total_is_scaled_by_the_interval(self) -> None:
        self.assertAlmostEqual(sloydbench.shrink_percent(10.2, 30, 12), 6.12, places=6)
        self.assertAlmostEqual(sloydbench.shrink_percent(10.2, 30, 0), 10.2, places=6)

    def test_interval_ratio_moves_with_from_mc(self) -> None:
        # 30 -> 12 covers 18 moisture points, 24 -> 12 covers 12, so the wider
        # interval shrinks 1.5 times as much (the linear span model of D4).
        wide = sloydbench.shrink_percent(10.2, 30, 12)
        narrow = sloydbench.shrink_percent(10.2, 24, 12)
        self.assertAlmostEqual(wide / narrow, 1.5, places=9)

    def test_clamped_at_fibre_saturation_and_at_oven_dry(self) -> None:
        self.assertAlmostEqual(
            sloydbench.shrink_percent(10.2, 40, 12),
            sloydbench.shrink_percent(10.2, 30, 12),
            places=9,
        )
        self.assertAlmostEqual(sloydbench.shrink_percent(10.2, 30, -5), 10.2, places=9)

    def test_reverse_interval_swells(self) -> None:
        self.assertLess(sloydbench.shrink_percent(10.2, 12, 30), 0)

    def test_rows_carry_the_documented_fields_and_maths(self) -> None:
        species_row = sloydbench.find_species(
            sloydbench.merged_species([]), OAK
        )
        assert species_row is not None
        rows = sloydbench.shrinkage_rows(species_row, {"thickness": 40.0}, 30, 12)
        self.assertEqual([row["axis"] for row in rows], list(sloydbench.AXES))
        self.assertEqual(
            list(rows[0]),
            [
                "dimension",
                "green_mm",
                "axis",
                "total_pct",
                "shrink_pct",
                "dried_mm",
                "change_mm",
            ],
        )
        tangent = rows[0]
        self.assertAlmostEqual(tangent["shrink_pct"], 6.12, places=3)
        self.assertAlmostEqual(tangent["dried_mm"], 37.552, places=3)
        self.assertAlmostEqual(tangent["change_mm"], -2.448, places=3)
        self.assertAlmostEqual(
            tangent["dried_mm"], tangent["green_mm"] + tangent["change_mm"], places=6
        )


class ConfirmTests(unittest.TestCase):
    def test_yes_flag_skips_the_prompt(self) -> None:
        self.assertTrue(sloydbench.confirm("Delete?", True, False))

    def test_json_mode_without_yes_refuses_instead_of_prompting(self) -> None:
        with self.assertRaises(sloydbench.SloydError) as caught:
            sloydbench.confirm("Delete?", False, True)
        self.assertEqual(caught.exception.exit_code, 2)

    def test_non_tty_declines_without_blocking(self) -> None:
        with mock.patch.object(sloydbench.sys.stdin, "isatty", return_value=False):
            self.assertFalse(sloydbench.confirm("Delete?", False, False))

    def test_tty_answer_is_read(self) -> None:
        fake_stdin = mock.MagicMock()
        fake_stdin.isatty.return_value = True
        fake_stdin.readline.return_value = "y\n"
        with mock.patch.object(sloydbench.sys, "stdin", fake_stdin), mock.patch.object(
            sloydbench.sys, "stderr", mock.MagicMock()
        ):
            self.assertTrue(sloydbench.confirm("Delete?", False, False))


class EmptyStateJsonTests(TempHome):
    def test_log_list_empty_json_shape(self) -> None:
        result = self.run_cli("log", "list", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(list(payload)[:2], ["ok", "command"])
        self.assertEqual(payload["command"], "log list")
        self.assertEqual(payload["count"], 0)
        self.assertEqual(payload["entries"], [])
        self.assertTrue(payload["hint"])

    def test_log_list_empty_text_does_not_create_a_store(self) -> None:
        result = self.run_cli("log", "list")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("No projects yet", result.stdout)
        self.assertIn("sloydbench log add", result.stdout)
        self.assertFalse(self.home.exists())

    def test_joints_search_without_matches_json(self) -> None:
        result = self.run_cli("joints", "--q", "zzzz", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["count"], 0)
        self.assertEqual(payload["joints"], [])
        self.assertIn("No joints match", payload["hint"])

    def test_species_json_lists_ten_presets(self) -> None:
        result = self.run_cli("species", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(list(payload)[:2], ["ok", "command"])
        self.assertEqual(payload["count"], 10)
        first = payload["species"][0]
        self.assertEqual(
            list(first),
            [
                "name",
                "tangential",
                "radial",
                "longitudinal",
                "note",
                "source",
                "origin",
            ],
        )
        self.assertEqual(first["origin"], "builtin")
        self.assertTrue(all(row["note"] for row in payload["species"]))


class JointCommandTests(TempHome):
    def test_table_lists_all_ten_with_descriptions(self) -> None:
        result = self.run_cli("joints")
        self.assertEqual(result.returncode, 0, result.stderr)
        for joint in sloydbench.JOINTS:
            self.assertIn(joint["name"], result.stdout)
            self.assertIn(joint["description"], result.stdout)
        self.assertIn("10 joints.", result.stdout)

    def test_alias_resolves_to_one_record(self) -> None:
        result = self.run_cli("joints", "M&T")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Mortise and tenon", result.stdout)
        self.assertIn("description", result.stdout)

    def test_search_counts_match_rows(self) -> None:
        result = self.run_cli("joints", "--q", "wedge", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["count"], len(payload["joints"]))
        self.assertEqual(payload["count"], 2)
        names = [row["name"] for row in payload["joints"]]
        self.assertIn("Wedged through tenon", names)
        self.assertIn("Tusk tenon", names)

    def test_unknown_joint_exits_three_with_suggestion(self) -> None:
        result = self.run_cli("joints", "doovetail")
        self.assertEqual(result.returncode, 3)
        self.assertEqual(result.stdout, "")
        lines = result.stderr.strip().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("error:"))
        self.assertIn("Dovetail", lines[0])
        self.assertIn("Next:", lines[0])


class LogLifecycleTests(TempHome):
    def test_add_stores_an_entry_and_echoes_it(self) -> None:
        result = self.run_cli(
            "log",
            "add",
            "--title",
            "Bench seat",
            "--species",
            OAK,
            "--joints",
            "mortise and tenon",
            "--thickness",
            "40",
            "--notes",
            "Riven from the gate oak.",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("created L-0001", result.stdout)
        document = self.read_logs()
        entry = document["entries"][0]
        self.assertEqual(entry["id"], "L-0001")
        self.assertEqual(entry["status"], "planned")
        self.assertEqual(entry["species"], OAK)
        self.assertEqual(entry["joints"], ["Mortise and tenon"])
        self.assertEqual(entry["green_dimensions"]["thickness_mm"], 40.0)
        self.assertIsNone(entry["green_dimensions"]["width_mm"])
        self.assertRegex(entry["created_at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual(entry["created_at"], entry["updated_at"])

    def test_add_json_envelope_and_key_order(self) -> None:
        result = self.run_cli(
            "log", "add", "--title", "Frame", "--species", OAK, "--joints", "M&T", "--json"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(list(payload)[:3], ["ok", "command", "action"])
        self.assertEqual(payload["command"], "log add")
        self.assertEqual(payload["action"], "created")
        self.assertEqual(
            list(payload["entry"]),
            [
                "id",
                "title",
                "species",
                "joints",
                "green_dimensions",
                "start_date",
                "status",
                "notes",
                "created_at",
                "updated_at",
            ],
        )
        self.assertEqual(payload["entry"]["joints"], ["Mortise and tenon"])
        self.assertEqual(
            list(payload["entry"]["green_dimensions"]),
            ["thickness_mm", "width_mm", "length_mm"],
        )

    def test_duplicate_aliases_store_one_canonical_joint(self) -> None:
        result = self.run_cli(
            "log",
            "add",
            "--title",
            "Frame",
            "--species",
            OAK,
            "--joints",
            "M&T",
            "--joints",
            "mortise and tenon",
            "--joints",
            "Dovetail",
            "--json",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["entry"]["joints"], ["Mortise and tenon", "Dovetail"])

    def test_list_shows_rows_in_id_order(self) -> None:
        for title in ("Bench seat", "Stool"):
            self.assertEqual(
                self.run_cli("log", "add", "--title", title, "--species", OAK).returncode,
                0,
            )
        result = self.run_cli("log", "list")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("id", result.stdout.splitlines()[0])
        self.assertLess(result.stdout.index("L-0001"), result.stdout.index("L-0002"))
        self.assertIn("2 project(s).", result.stdout)

    def test_list_status_filter(self) -> None:
        self.run_cli("log", "add", "--title", "Bench seat", "--species", OAK)
        self.run_cli("log", "add", "--title", "Stool", "--species", OAK)
        self.run_cli("log", "status", "L-0002", "done")
        result = self.run_cli("log", "list", "--status", "done", "--json")
        payload = json.loads(result.stdout)
        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["entries"][0]["id"], "L-0002")
        empty = json.loads(
            self.run_cli("log", "list", "--status", "abandoned", "--json").stdout
        )
        self.assertEqual(empty["count"], 0)
        self.assertEqual(empty["entries"], [])
        self.assertTrue(empty["hint"])

    def test_show_describes_every_stored_joint(self) -> None:
        self.run_cli(
            "log",
            "add",
            "--title",
            "Bench seat",
            "--species",
            OAK,
            "--joints",
            "M&T",
            "--joints",
            "Dovetail",
        )
        result = self.run_cli("log", "show", "L-0001")
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        for name in ("Mortise and tenon", "Dovetail"):
            index = lines.index(f"  {name}")
            description = sloydbench.lookup_joint(name)["description"]
            self.assertEqual(lines[index + 1].strip(), description)
        self.assertIn("green dims", result.stdout)

    def test_status_changes_and_stamps_updated_at(self) -> None:
        self.run_cli("log", "add", "--title", "Bench seat", "--species", OAK)
        before = self.read_logs()["entries"][0]["updated_at"]
        time.sleep(1.05)
        result = self.run_cli("log", "status", "L-0001", "done")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("planned -> done", result.stdout)
        entry = self.read_logs()["entries"][0]
        self.assertEqual(entry["status"], "done")
        self.assertNotEqual(entry["updated_at"], before)
        self.assertEqual(entry["created_at"], before)

    def test_status_rejects_an_unknown_status(self) -> None:
        self.run_cli("log", "add", "--title", "Bench seat", "--species", OAK)
        result = self.run_cli("log", "status", "L-0001", "finished")
        self.assertEqual(result.returncode, 2)
        self.assertIn("planned, in_progress, done, abandoned", result.stderr)

    def test_show_unknown_id_exits_three_as_json(self) -> None:
        result = self.run_cli("log", "show", "L-9999", "--json")
        self.assertEqual(result.returncode, 3)
        payload = json.loads(result.stdout)
        self.assertEqual(list(payload)[:2], ["ok", "command"])
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "NOT_FOUND")
        self.assertEqual(payload["error"]["exit_code"], 3)
        self.assertIn("no project with id L-9999", payload["error"]["message"])
        self.assertIsInstance(payload["error"]["context"], dict)
        lines = result.stderr.strip().splitlines()
        self.assertEqual(len(lines), 1)

    def test_rm_requires_confirmation_then_deletes(self) -> None:
        self.run_cli("log", "add", "--title", "Bench seat", "--species", OAK)
        cancelled = self.run_cli("log", "rm", "L-0001")
        self.assertEqual(cancelled.returncode, 0)
        self.assertIn("Cancelled. Nothing deleted.", cancelled.stdout)
        self.assertEqual(len(self.read_logs()["entries"]), 1)
        deleted = self.run_cli("log", "rm", "L-0001", "--yes")
        self.assertEqual(deleted.returncode, 0, deleted.stderr)
        self.assertIn("Deleted L-0001 Bench seat.", deleted.stdout)
        self.assertEqual(self.read_logs()["entries"], [])

    def test_deleted_id_is_never_reissued(self) -> None:
        self.run_cli("log", "add", "--title", "First", "--species", OAK)
        self.run_cli("log", "add", "--title", "Second", "--species", OAK)
        self.run_cli("log", "rm", "L-0002", "--yes")
        payload = json.loads(
            self.run_cli("log", "add", "--title", "Third", "--species", OAK, "--json").stdout
        )
        self.assertEqual(payload["entry"]["id"], "L-0003")

    def test_unknown_joint_writes_nothing(self) -> None:
        result = self.run_cli(
            "log", "add", "--title", "Frame", "--species", OAK, "--joints", "doovetail"
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("Dovetail", result.stderr)
        self.assertFalse(self.logs_file().exists())

    def test_unknown_species_writes_nothing(self) -> None:
        result = self.run_cli("log", "add", "--title", "Frame", "--species", "Oke")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Oak (European)", result.stderr)
        self.assertFalse(self.logs_file().exists())

    def test_bad_title_and_dimension_are_rejected(self) -> None:
        self.assertEqual(
            self.run_cli("log", "add", "--species", OAK).returncode,
            2,
        )
        self.assertEqual(
            self.run_cli("log", "add", "--title", "x" * 81, "--species", OAK).returncode,
            2,
        )
        negative = self.run_cli(
            "log", "add", "--title", "Frame", "--species", OAK, "--thickness", "-4"
        )
        self.assertEqual(negative.returncode, 2)
        self.assertIn("greater than 0", negative.stderr)


class ShrinkageCommandTests(TempHome):
    def test_interval_output(self) -> None:
        result = self.run_cli(
            "shrinkage",
            "--species",
            OAK,
            "--thickness",
            "40",
            "--from-mc",
            "30",
            "--to-mc",
            "12",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        for axis in sloydbench.AXES:
            self.assertIn(axis, result.stdout)
        self.assertIn("6.12", result.stdout)
        self.assertIn("delta_mc", result.stdout)

    def test_narrower_interval_shrinks_proportionally_less(self) -> None:
        wide = json.loads(
            self.run_cli(
                "shrinkage", "--species", OAK, "--thickness", "40",
                "--from-mc", "30", "--to-mc", "12", "--json",
            ).stdout
        )
        narrow = json.loads(
            self.run_cli(
                "shrinkage", "--species", OAK, "--thickness", "40",
                "--from-mc", "24", "--to-mc", "12", "--json",
            ).stdout
        )
        for wide_row, narrow_row in zip(wide["rows"], narrow["rows"]):
            self.assertAlmostEqual(
                wide_row["shrink_pct"] / narrow_row["shrink_pct"], 1.5, places=3
            )
            self.assertAlmostEqual(
                wide_row["change_mm"] / narrow_row["change_mm"], 1.5, places=3
            )

    def test_json_row_fields(self) -> None:
        result = self.run_cli(
            "shrinkage", "--species", OAK, "--thickness", "40", "--width", "210", "--json"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(list(payload)[:2], ["ok", "command"])
        self.assertEqual(payload["command"], "shrinkage")
        self.assertEqual(payload["species"], OAK)
        self.assertEqual((payload["from_mc"], payload["to_mc"], payload["delta_mc"]), (30.0, 12.0, 18.0))
        self.assertEqual(payload["count"], 6)
        self.assertEqual(
            list(payload["rows"][0]),
            [
                "dimension",
                "green_mm",
                "axis",
                "total_pct",
                "shrink_pct",
                "dried_mm",
                "change_mm",
            ],
        )
        dimensions = [row["dimension"] for row in payload["rows"]]
        self.assertEqual(dimensions, ["thickness"] * 3 + ["width"] * 3)

    def test_unknown_species_exits_three_with_suggestion(self) -> None:
        result = self.run_cli("shrinkage", "--species", "Oke", "--thickness", "40", "--json")
        self.assertEqual(result.returncode, 3)
        payload = json.loads(result.stdout)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "UNKNOWN_SPECIES")
        self.assertEqual(payload["error"]["exit_code"], 3)
        self.assertIn("Oak (European)", payload["error"]["context"]["suggestions"])

    def test_missing_dimension_and_bad_moisture_exit_two(self) -> None:
        no_dimension = self.run_cli("shrinkage", "--species", OAK)
        self.assertEqual(no_dimension.returncode, 2)
        self.assertIn("--thickness", no_dimension.stderr)
        high = self.run_cli("shrinkage", "--species", OAK, "--thickness", "40", "--from-mc", "101")
        self.assertEqual(high.returncode, 2)
        self.assertIn("between 0 and 100", high.stderr)

    def test_missing_species_exits_two_with_one_stderr_line(self) -> None:
        result = self.run_cli("shrinkage", "--json", "--thickness", "40")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(len(result.stderr.strip().splitlines()), 1)
        self.assertNotIn("usage:", result.stderr.lower())


class SpeciesOverrideTests(TempHome):
    def write_override(self, rows: list[dict]) -> Path:
        path = Path(self._tmp.name) / "override.json"
        path.write_text(json.dumps({"version": 1, "species": rows}), encoding="utf-8")
        return path

    def test_import_adds_and_replaces_then_reset_clears(self) -> None:
        path = self.write_override(
            [
                {
                    "name": "Hazel (Common)",
                    "tangential": 6.2,
                    "radial": 3.4,
                    "longitudinal": 0.2,
                    "note": "Coppice staple for hurdles and hoops.",
                },
                {
                    "name": OAK,
                    "tangential": 9.4,
                    "radial": 4.6,
                    "longitudinal": 0.4,
                    "note": "Local yard figure.",
                },
            ]
        )
        imported = self.run_cli("species", "import", str(path))
        self.assertEqual(imported.returncode, 0, imported.stderr)
        self.assertIn("1 added, 1 replaced", imported.stdout)

        merged = json.loads(self.run_cli("species", "--json").stdout)
        by_name = {row["name"]: row for row in merged["species"]}
        self.assertEqual(by_name["Hazel (Common)"]["origin"], "override")
        self.assertEqual(by_name[OAK]["origin"], "override")
        self.assertEqual(by_name[OAK]["tangential"], 9.4)
        self.assertEqual(by_name["Oak (Red, American)"]["origin"], "builtin")

        overridden = json.loads(
            self.run_cli("shrinkage", "--species", OAK, "--thickness", "40", "--json").stdout
        )
        self.assertAlmostEqual(overridden["rows"][0]["total_pct"], 9.4, places=3)
        hazel = json.loads(
            self.run_cli(
                "shrinkage", "--species", "Hazel (Common)", "--thickness", "50", "--json"
            ).stdout
        )
        self.assertEqual(hazel["species"], "Hazel (Common)")

        reset = self.run_cli("species", "reset", "--yes")
        self.assertEqual(reset.returncode, 0, reset.stderr)
        self.assertIn("Removed 2 override(s).", reset.stdout)
        after = json.loads(self.run_cli("species", "--json").stdout)
        self.assertEqual(after["count"], 10)
        self.assertTrue(all(row["origin"] == "builtin" for row in after["species"]))

    def test_reset_without_overrides_is_a_no_op(self) -> None:
        result = self.run_cli("species", "reset", "--yes")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("No overrides to remove.", result.stdout)

    def test_reset_declines_without_a_tty(self) -> None:
        path = self.write_override(
            [{"name": "Hazel (Common)", "tangential": 6.2, "radial": 3.4, "longitudinal": 0.2}]
        )
        self.assertEqual(self.run_cli("species", "import", str(path)).returncode, 0)
        result = self.run_cli("species", "reset")
        self.assertEqual(result.returncode, 0)
        self.assertIn("Cancelled. Nothing removed.", result.stdout)
        self.assertEqual(len(json.loads(self.run_cli("species", "--json").stdout)["species"]), 11)

    def test_bad_field_is_named_and_exit_two(self) -> None:
        path = self.write_override(
            [{"name": "Hazel", "tangential": "swift", "radial": 3.4, "longitudinal": 0.2}]
        )
        result = self.run_cli("species", "import", str(path))
        self.assertEqual(result.returncode, 2)
        self.assertIn("tangential", result.stderr)
        self.assertFalse((self.home / "species_override.json").exists())

    def test_missing_file_exits_two(self) -> None:
        result = self.run_cli("species", "import", str(Path(self._tmp.name) / "nope.json"))
        self.assertEqual(result.returncode, 2)
        self.assertIn("no such file", result.stderr)

    def test_wrong_document_version_exits_two(self) -> None:
        path = Path(self._tmp.name) / "v2.json"
        path.write_text(
            json.dumps(
                {
                    "version": 2,
                    "species": [
                        {
                            "name": "Hazel (Common)",
                            "tangential": 6.2,
                            "radial": 3.4,
                            "longitudinal": 0.2,
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        result = self.run_cli("species", "import", str(path))
        self.assertEqual(result.returncode, 2)
        self.assertIn("version", result.stderr)

    def test_import_without_path_exits_two(self) -> None:
        result = self.run_cli("species", "import")
        self.assertEqual(result.returncode, 2)
        self.assertIn("file path", result.stderr)


class LargeStoreTests(TempHome):
    def test_thousand_entry_store_lists_in_id_order(self) -> None:
        entries = [
            {
                "id": f"L-{number:04d}",
                "title": f"Project number {number}",
                "species": OAK,
                "joints": ["Mortise and tenon"],
                "green_dimensions": {"thickness_mm": 40.0, "width_mm": None, "length_mm": None},
                "start_date": "2024-05-01",
                "status": "planned",
                "notes": "",
                "created_at": "2024-05-01T09:30:00Z",
                "updated_at": "2024-05-01T09:30:00Z",
            }
            for number in range(1, 1001)
        ]
        self.home.mkdir(parents=True)
        self.logs_file().write_text(
            json.dumps({"version": 1, "entries": entries, "last_id": "L-1000"}),
            encoding="utf-8",
        )
        started = time.monotonic()
        result = self.run_cli("log", "list", "--json")
        elapsed = time.monotonic() - started
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["count"], 1000)
        self.assertEqual(payload["entries"][0]["id"], "L-0001")
        self.assertEqual(payload["entries"][-1]["id"], "L-1000")
        self.assertLess(elapsed, 5.0)

        added = self.run_cli("log", "add", "--title", "Newest", "--species", OAK, "--json")
        self.assertEqual(added.returncode, 0, added.stderr)
        self.assertEqual(json.loads(added.stdout)["entry"]["id"], "L-1001")


class DataSafetyTests(TempHome):
    def test_corrupt_json_reports_line_column_and_backup_without_writing(self) -> None:
        self.home.mkdir(parents=True)
        broken = '{\n  "version": 1,\n  "entries": [\n    oops\n  ]\n}\n'
        self.logs_file().write_text(broken, encoding="utf-8")
        before = self.logs_file().read_bytes()

        result = self.run_cli("log", "list")
        self.assertEqual(result.returncode, 4)
        lines = result.stderr.strip().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertIn(str(self.logs_file()), lines[0])
        self.assertIn("line 4", lines[0])
        self.assertIn("column", lines[0])
        self.assertIn("logs.json.bak", lines[0])
        self.assertEqual(self.logs_file().read_bytes(), before)
        self.assertFalse((self.home / "logs.json.bak").exists())

    def test_non_utf8_reports_exit_four_and_writes_nothing(self) -> None:
        self.home.mkdir(parents=True)
        self.logs_file().write_bytes(b"\xff\xfe\x00bad")
        result = self.run_cli("log", "list")
        self.assertEqual(result.returncode, 4)
        self.assertIn("UTF-8", result.stderr)
        self.assertEqual(self.logs_file().read_bytes(), b"\xff\xfe\x00bad")
        self.assertFalse((self.home / "logs.json.bak").exists())

    def test_second_write_rotates_the_backup(self) -> None:
        self.run_cli("log", "add", "--title", "First", "--species", OAK)
        first = self.logs_file().read_bytes()
        self.run_cli("log", "add", "--title", "Second", "--species", OAK)
        backup = self.home / "logs.json.bak"
        self.assertTrue(backup.exists())
        self.assertEqual(backup.read_bytes(), first)
        self.assertEqual(len(self.read_logs()["entries"]), 2)

    def test_writes_leave_no_temp_files(self) -> None:
        self.run_cli("log", "add", "--title", "First", "--species", OAK)
        self.run_cli("log", "add", "--title", "Second", "--species", OAK)
        leftovers = [path.name for path in self.home.iterdir() if path.name.endswith(".tmp")]
        self.assertEqual(leftovers, [])
        self.assertEqual(
            sorted(path.name for path in self.home.iterdir()),
            ["logs.json", "logs.json.bak"],
        )

    def test_unexpected_shape_is_reported_as_corrupt(self) -> None:
        self.home.mkdir(parents=True)
        self.logs_file().write_text('{"version": 1}', encoding="utf-8")
        result = self.run_cli("log", "list")
        self.assertEqual(result.returncode, 4)
        self.assertIn("unexpected shape", result.stderr)


class StoreLocationTests(TempHome):
    """All user data lives in the $SLOYD directory ($SLOYDBENCH_HOME is an alias)."""

    def test_sloyd_directory_is_used(self) -> None:
        target = Path(self._tmp.name) / "sloyd-store"
        env = {k: v for k, v in os.environ.items() if k not in sloydbench.STORE_ENV_VARS}
        env["SLOYD"] = str(target)
        env["HOME"] = self._tmp.name
        result = subprocess.run(
            [sys.executable, SCRIPT, "log", "add", "--title", "Bench", "--species", OAK],
            capture_output=True,
            text=True,
            input="",
            env=env,
            timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((target / "logs.json").exists())
        self.assertFalse((Path(self._tmp.name) / ".sloydbench").exists())

    def test_home_path_prefers_sloyd_then_the_alias(self) -> None:
        with mock.patch.dict(
            os.environ, {"SLOYD": "/tmp/sloyd-primary", "SLOYDBENCH_HOME": "/tmp/sloyd-alias"}
        ):
            self.assertEqual(str(sloydbench.home_path()), "/tmp/sloyd-primary")

    def test_home_path_accepts_the_documented_alias(self) -> None:
        with mock.patch.dict(os.environ, {"SLOYDBENCH_HOME": "/tmp/sloyd-alias"}):
            os.environ.pop("SLOYD", None)
            self.assertEqual(str(sloydbench.home_path()), "/tmp/sloyd-alias")

    def test_home_path_defaults_to_the_home_directory(self) -> None:
        with mock.patch.dict(os.environ, {"HOME": "/tmp/sloyd-home"}):
            for variable in sloydbench.STORE_ENV_VARS:
                os.environ.pop(variable, None)
            self.assertEqual(str(sloydbench.home_path()), "/tmp/sloyd-home/.sloydbench")


class OfflineInstallTests(unittest.TestCase):
    """The install path and the runtime must never reach the network."""

    def setUp(self) -> None:
        self.root = Path(sloydbench.__file__).resolve().parent

    def test_install_script_never_reaches_an_index(self) -> None:
        script = (self.root / "install.sh").read_text(encoding="utf-8")
        self.assertIn("--no-index", script)
        self.assertNotIn("--upgrade pip", script)
        for forbidden in ("apt-get", "apk ", "yum ", "brew ", "sudo ", "systemctl"):
            self.assertNotIn(forbidden, script)

    def test_install_script_does_not_start_anything(self) -> None:
        script = (self.root / "install.sh").read_text(encoding="utf-8")
        for line in script.splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            self.assertFalse(stripped.startswith("exec "), line)
            self.assertNotIn("sloydbench log", stripped)
            self.assertNotIn("demo.sh &", stripped)

    def test_runtime_imports_only_the_standard_library(self) -> None:
        tree = ast.parse((self.root / "sloydbench.py").read_text(encoding="utf-8"))
        imported: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        allowed = set(sys.stdlib_module_names) | {"__future__"}
        self.assertEqual(imported - allowed, set())
        self.assertIn("argparse", imported)


class DesignTokenTests(unittest.TestCase):
    """The committed design direction is data, so it can be asserted, not just described."""

    def test_committed_tokens(self) -> None:
        tokens = sloydbench.DESIGN_TOKENS
        self.assertEqual(tokens["accent_hex"], "#b1632f")
        self.assertEqual(tokens["accent_oklch"], "oklch(0.58 0.12 52)")
        self.assertEqual(tokens["surface"], "terminal dark")
        self.assertEqual(tokens["type"], "monospace")
        self.assertEqual(tokens["density"], "compact")


class BootabilityTests(TempHome):
    """The delivered tar has no .env and no data directory: the bare tool must work."""

    def run_bare(self, *args: str) -> subprocess.CompletedProcess:
        env = dict(os.environ)
        env.pop("SLOYDBENCH_HOME", None)
        env["HOME"] = self._tmp.name
        return subprocess.run(
            [sys.executable, SCRIPT, *args],
            capture_output=True,
            text=True,
            input="",
            env=env,
            timeout=60,
            cwd=self._tmp.name,
        )

    def test_runs_from_any_directory_without_sloydbench_home(self) -> None:
        result = self.run_bare("log", "list")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("No projects yet", result.stdout)
        self.assertFalse((Path(self._tmp.name) / ".sloydbench").exists())

    def test_first_write_creates_the_default_store(self) -> None:
        created = self.run_bare(
            "log", "add", "--title", "Bench seat", "--species", OAK, "--json"
        )
        self.assertEqual(created.returncode, 0, created.stderr)
        store = Path(self._tmp.name) / ".sloydbench" / "logs.json"
        self.assertTrue(store.exists())
        self.assertEqual(json.loads(store.read_text())["entries"][0]["id"], "L-0001")

    def test_help_and_reference_tables_need_no_store(self) -> None:
        for args in (("--help",), ("joints",), ("species",)):
            result = self.run_bare(*args)
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((Path(self._tmp.name) / ".sloydbench").exists())


class HelpAndDispatchTests(TempHome):
    def test_help_lists_commands_examples_and_exit_codes(self) -> None:
        result = self.run_cli("--help")
        self.assertEqual(result.returncode, 0)
        for command in ("log add", "log list", "log show", "log status", "log rm",
                        "joints", "species", "shrinkage"):
            self.assertIn(command, result.stdout)
        for code in ("0  ok", "2  usage", "3  unknown", "4  corrupt"):
            self.assertIn(code, result.stdout)
        self.assertIn("--version", result.stdout)

    def test_bare_invocation_prints_help_and_exits_zero(self) -> None:
        result = self.run_cli()
        self.assertEqual(result.returncode, 0)
        self.assertIn("usage", result.stdout)

    def test_per_command_help(self) -> None:
        result = self.run_cli("log", "--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("--joints", result.stdout)
        self.assertIn("sloydbench log add", result.stdout)

    def test_unknown_option_is_one_line_and_exit_two(self) -> None:
        result = self.run_cli("log", "add", "--nope")
        self.assertEqual(result.returncode, 2)
        lines = result.stderr.strip().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("error:"))
        self.assertIn("Next:", lines[0])

    def test_unknown_command_suggests_the_closest_match(self) -> None:
        result = self.run_cli("jionts")
        self.assertEqual(result.returncode, 2)
        self.assertIn("joints", result.stderr)
        self.assertEqual(result.stderr.strip().count("\n"), 0)

    def test_version(self) -> None:
        result = self.run_cli("--version")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), f"sloydbench {sloydbench.VERSION}")

    def test_output_is_deterministic(self) -> None:
        first = self.run_cli("species")
        second = self.run_cli("species")
        self.assertEqual(first.stdout, second.stdout)
        joints_first = self.run_cli("joints")
        joints_second = self.run_cli("joints")
        self.assertEqual(joints_first.stdout, joints_second.stdout)


if __name__ == "__main__":
    unittest.main()
