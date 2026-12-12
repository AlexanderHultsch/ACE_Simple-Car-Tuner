"""Tests for the tyre names update of tools/tune.py (update_tyre_names, tyres-update) and for the stale tyre files that find_file, find_files and available_tyres must not use any more once the game package is there.

Synthetic data only: the game package is a small package packed by kspkg.cmd_pack in a scratch folder, the work folder holds plain state and library files; no game data.
"""
import contextlib
import copy
import io
import json
import os
import shutil
import tempfile

from support import Sandbox, run_main

import kspkg
import tune
import tyre_sets

S = "content\\cars\\common_phsx\\tyres\\"
FILES = ["road\\road_235_35_19_li91.tyre", "road\\road_205_55_16.tyre", "supercar\\supercar_265_30_19_li93.tyre",
         "road\\road_225_45_17_li1.tyre", "road\\road_225_45_17_li2.tyre", "eco\\road_195_65_15_li7.tyre", "road\\road_245_40_18_li1.tyre"]
OLD = S + "road\\road_235_35_19.tyre"
NEW = S + "road\\road_235_35_19_li91.tyre"
SAME = S + "road\\road_205_55_16.tyre"
SUPER_OLD, SUPER_NEW = S + "supercar\\supercar_265_30_19.tyre", S + "supercar\\supercar_265_30_19_li93.tyre"
TWO = S + "road\\road_225_45_17.tyre"
NONE = S + "road\\road_195_65_15.tyre"
UP = S + "road\\road_245_40_18_li1.tyre"
OLD_UP = "CONTENT/CARS/COMMON_PHSX/TYRES/ROAD/ROAD_245_40_18.TYRE"


def g(path):
    return "game:" + path


def choice(*pairs, **more):
    return dict({"sets": [{"front": f, "rear": r} for f, r in pairs], "split": False}, **more)


def pack(dst, names):
    src = tempfile.mkdtemp()
    try:
        for rel in names:
            p = os.path.join(src, "content", "cars", "common_phsx", "tyres", *rel.split("\\"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(b"tyre " + rel.encode())
        with contextlib.redirect_stdout(io.StringIO()):
            kspkg.cmd_pack(src, dst)
    finally:
        shutil.rmtree(src)


class World(Sandbox):
    def setUp(self):
        super().setUp()
        self.work = str(self.d / "work")
        self.game = str(self.d / "content.kspkg")
        pack(self.game, FILES)
        os.makedirs(self.work)

    def library(self, tyre_id, source, values=None):
        tune.save_tyre(self.work, tyre_id, "Tyre " + tyre_id, "T", source, values if values is not None else {"tyre_grip_lateral": 1.4})

    def state_file(self, rel, state):
        return self.write(os.path.join(self.work, "ks_x", *rel.split("/")), state)

    def read(self, rel):
        with open(os.path.join(self.work, "ks_x", *rel.split("/")), encoding="utf-8") as f:
            return json.load(f)

    def snapshot(self):
        found = {}
        for dp, _, names in os.walk(self.work):
            for n in names:
                with open(os.path.join(dp, n), "rb") as f:
                    found[os.path.join(dp, n)] = f.read()
        return found

    def update(self, **kw):
        return tune.update_tyre_names(self.work, self.game, **kw)


class TestMapping(World):
    def test_a_name_with_a_load_index_replaces_the_old_one_written_as_the_package_lists_it(self):
        self.library("front", OLD)
        res = self.update()
        self.assertEqual(res, {"changed": [{"where": "own tyre front", "old": OLD, "new": NEW}], "ambiguous": [], "missing": [], "locked": []})
        self.assertEqual(tune.load_tyre(self.work, "front")["source"], NEW)

    def test_the_old_path_in_any_case_and_slashes_is_found(self):
        self.library("front", OLD.upper().replace("\\", "/"))
        self.assertEqual(self.update()["changed"][0]["new"], NEW)

    def test_a_path_the_package_lists_is_kept_whatever_its_case(self):
        self.library("a", SAME)
        self.library("b", SAME.upper())
        self.assertEqual(self.update(), {"changed": [], "ambiguous": [], "missing": [], "locked": []})
        self.assertEqual(tune.load_tyre(self.work, "b")["source"], SAME.upper())

    def test_two_files_with_load_indexes_are_ambiguous_and_the_path_stays(self):
        self.library("two", TWO)
        res = self.update()
        self.assertEqual(res["changed"], [])
        self.assertEqual(res["ambiguous"], [{"where": "own tyre two", "old": TWO,
                                             "candidates": [S + "road\\road_225_45_17_li1.tyre", S + "road\\road_225_45_17_li2.tyre"]}])
        self.assertEqual(tune.load_tyre(self.work, "two")["source"], TWO)

    def test_no_file_and_a_file_of_another_folder_are_missing(self):
        self.library("none", NONE)
        self.library("gone", S + "road\\road_999_99_99.tyre")
        res = self.update()
        self.assertEqual(res["changed"] + res["ambiguous"], [])
        self.assertEqual(sorted(m["where"] for m in res["missing"]), ["own tyre gone", "own tyre none"])
        self.assertEqual(tune.load_tyre(self.work, "none")["source"], NONE)

    def test_the_new_name_is_written_with_the_case_the_package_lists(self):
        names = tyre_sets.package_names([tyre_sets.tyre_entry(S + "Road\\Road_235_35_19_LI91.tyre"), tyre_sets.tyre_entry(S + "road\\other_li1.tyre")])
        self.assertEqual(tyre_sets.renamed_candidates(names, OLD.upper()), [S + "Road\\Road_235_35_19_LI91.tyre"])
        self.assertEqual(tyre_sets.renamed_candidates(names, S + "road\\other.tyre.bak"), [])
        self.assertEqual(tyre_sets.renamed_candidates(names, S + "eco\\road_235_35_19.tyre"), [])

    def test_the_load_index_must_follow_the_whole_old_name(self):
        self.library("size", S + "road\\road_235_35.tyre")
        self.assertEqual(len(self.update()["missing"]), 1)

    def test_the_values_of_an_own_tyre_are_kept_and_other_tyres_are_not_written(self):
        self.library("front", OLD, {"tyre_grip_lateral": 1.353434, "tyre_thermal_curve": "supercar"})
        self.library("same", SAME)
        before = self.snapshot()[tune.tyre_path(self.work, "same")]
        self.update()
        self.assertEqual(tune.load_tyre(self.work, "front")["values"], {"tyre_grip_lateral": 1.353434, "tyre_thermal_curve": "supercar"})
        self.assertEqual(self.snapshot()[tune.tyre_path(self.work, "same")], before)

    def test_a_damaged_library_file_is_ignored(self):
        self.write(tune.tyre_path(self.work, "bad"), "{not json")
        self.assertEqual(self.update(), {"changed": [], "ambiguous": [], "missing": [], "locked": []})

    def test_without_the_package_it_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "the game package .* was not found"):
            tune.update_tyre_names(self.work, str(self.d / "none.kspkg"))


class TestStates(World):
    def setUp(self):
        super().setUp()
        self.old = choice((g(OLD), g(SUPER_OLD)), (g(SAME), g(SAME)), start_front=g(OLD), start_rear=g(SUPER_OLD))

    def test_every_place_of_a_state_is_mapped(self):
        split = {"split": True, "fronts": [g(OLD), g(SAME)], "rears": [g(SUPER_OLD)], "start_front": g(SAME), "start_rear": g(SUPER_OLD)}
        self.state_file("tune_state.json", {"limiter": 1, tune.TYRE_KEY: self.old})
        self.state_file("draft_state.json", {tune.TYRE_KEY: split})
        self.state_file("tunes/ax01/tune_state.json", {tune.TYRE_KEY: self.old})
        self.state_file("tunes/ax01/meta.json", {"stock": "ks_x"})
        self.state_file("versions/v01/tune_state.json", {tune.TYRE_KEY: self.old})
        self.state_file("tunes/ax01/versions/v02/tune_state.json", {tune.TYRE_KEY: split})
        res = self.update()
        self.assertEqual([c["where"] for c in res["changed"]], [
            "ks_x / ax_x", "ks_x / ax_x", "ks_x / ax_x / v01", "ks_x / ax_x / v01", "ks_x / ax01", "ks_x / ax01",
            "ks_x / ax01 / v02", "ks_x / ax01 / v02", "ks_x (draft)", "ks_x (draft)"])
        new = choice((g(NEW), g(SUPER_NEW)), (g(SAME), g(SAME)), start_front=g(NEW), start_rear=g(SUPER_NEW))
        new_split = {"split": True, "fronts": [g(NEW), g(SAME)], "rears": [g(SUPER_NEW)], "start_front": g(SAME), "start_rear": g(SUPER_NEW)}
        self.assertEqual(self.read("tune_state.json"), {"limiter": 1, tune.TYRE_KEY: new})
        self.assertEqual(self.read("versions/v01/tune_state.json"), {tune.TYRE_KEY: new})
        self.assertEqual(self.read("tunes/ax01/tune_state.json"), {tune.TYRE_KEY: new})
        self.assertEqual(self.read("tunes/ax01/versions/v02/tune_state.json"), {tune.TYRE_KEY: new_split})
        self.assertEqual(self.read("draft_state.json"), {tune.TYRE_KEY: new_split})
        for rel in ("tune_state.json", "versions/v01/tune_state.json", "draft_state.json", "tunes/ax01/versions/v02/tune_state.json"):
            tune.saved_tyres(self.read(rel))

    def test_a_locked_version_is_listed_and_not_changed(self):
        self.state_file("tune_state.json", {"limiter": 1})
        self.state_file("versions/v01/tune_state.json", {tune.TYRE_KEY: self.old})
        self.state_file("versions/v01/meta.json", {"name": "Grip", "locked": True})
        self.state_file("versions/v02/tune_state.json", {tune.TYRE_KEY: self.old})
        before = self.snapshot()
        res = self.update()
        self.assertEqual([(c["where"], c["old"], c["new"]) for c in res["locked"]], [("ks_x / ax_x / v01", OLD, NEW), ("ks_x / ax_x / v01", SUPER_OLD, SUPER_NEW)])
        self.assertEqual({c["where"] for c in res["changed"]}, {"ks_x / ax_x / v02"})
        self.assertEqual(self.read("versions/v01/tune_state.json"), {tune.TYRE_KEY: self.old})
        self.assertEqual([p for p, d in self.snapshot().items() if before.get(p) != d], [os.path.join(self.work, "ks_x", "versions", "v02", "tune_state.json")])

    def test_two_old_tyres_that_map_to_one_new_tyre_are_merged_in_order(self):
        both = choice((g(OLD), g(SAME)), (g(NEW), g(SAME)), (g(SAME), g(OLD)), start_front=g(NEW), start_rear=g(SAME))
        self.state_file("tune_state.json", {tune.TYRE_KEY: both})
        self.update()
        self.assertEqual(self.read("tune_state.json")[tune.TYRE_KEY],
                         choice((g(NEW), g(SAME)), (g(SAME), g(NEW)), start_front=g(NEW), start_rear=g(SAME)))
        split = {"split": True, "fronts": [g(OLD), g(SAME), g(NEW)], "rears": [g(SAME)], "start_front": g(NEW), "start_rear": g(SAME)}
        self.state_file("draft_state.json", {tune.TYRE_KEY: split})
        self.update()
        self.assertEqual(self.read("draft_state.json")[tune.TYRE_KEY]["fronts"], [g(NEW), g(SAME)])

    def test_ambiguous_missing_and_own_keys_stay_and_the_rest_changes(self):
        self.state_file("tune_state.json", {tune.TYRE_KEY: choice((g(TWO), g(NONE)), ("own:mine", g(OLD)), start_front=g(TWO), start_rear=g(NONE))})
        res = self.update()
        self.assertEqual([(c["old"], c["new"]) for c in res["changed"]], [(OLD, NEW)])
        self.assertEqual([a["old"] for a in res["ambiguous"]], [TWO])
        self.assertEqual([m["old"] for m in res["missing"]], [NONE])
        self.assertEqual(self.read("tune_state.json")[tune.TYRE_KEY],
                         choice((g(TWO), g(NONE)), ("own:mine", g(NEW)), start_front=g(TWO), start_rear=g(NONE)))

    def test_the_new_name_is_written_with_the_case_of_the_package(self):
        self.state_file("tune_state.json", {tune.TYRE_KEY: choice((g(OLD_UP), g(OLD_UP)))})
        self.update()
        self.assertEqual(self.read("tune_state.json")[tune.TYRE_KEY]["sets"], [{"front": g(UP), "rear": g(UP)}])

    def test_states_without_a_choice_or_with_the_old_list_form_or_damaged_are_left_alone(self):
        self.state_file("tune_state.json", {"limiter": 1})
        self.state_file("draft_state.json", {tune.TYRE_KEY: ["stock:%s|%s" % (OLD, OLD)]})
        self.state_file("versions/v01/tune_state.json", {tune.TYRE_KEY: {"sets": "x"}})
        self.state_file("versions/v02/tune_state.json", "{not json")
        before = self.snapshot()
        self.assertEqual(self.update(), {"changed": [], "ambiguous": [], "missing": [], "locked": []})
        self.assertEqual(self.snapshot(), before)

    def test_a_dry_run_writes_nothing_and_reports_the_same(self):
        self.library("front", OLD)
        self.state_file("tune_state.json", {tune.TYRE_KEY: self.old})
        self.state_file("versions/v01/tune_state.json", {tune.TYRE_KEY: self.old})
        before = self.snapshot()
        dry = self.update(dry_run=True)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(len(dry["changed"]), 5)
        self.assertEqual(self.update(), dry)
        self.assertNotEqual(self.snapshot(), before)

    def test_a_second_run_has_nothing_to_update(self):
        self.library("front", OLD)
        self.state_file("tune_state.json", {tune.TYRE_KEY: self.old})
        self.update()
        after = self.snapshot()
        self.assertEqual(self.update(), {"changed": [], "ambiguous": [], "missing": [], "locked": []})
        self.assertEqual(self.snapshot(), after)

    def test_no_temporary_files_are_left(self):
        self.library("front", OLD)
        self.state_file("tune_state.json", {tune.TYRE_KEY: self.old})
        self.update()
        self.assertEqual([n for dp, _, ns in os.walk(self.work) for n in ns if n.endswith(".tmp")], [])


class TestCommand(World):
    def cmd(self, *argv, game=None):
        return run_main(tune.main, ["tune.py", "tyres-update", *argv, "--game", game or self.game, "--work", self.work])

    def test_nothing_to_update(self):
        self.assertEqual(self.cmd(), (0, "nothing to update\n", ""))

    def test_it_prints_the_changes_the_ambiguous_and_the_missing_paths_and_exits_0(self):
        self.library("front", OLD)
        self.library("two", TWO)
        self.library("none", NONE)
        code, out, err = self.cmd()
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out.splitlines(), [
            "changed own tyre front: %s -> %s" % (OLD, NEW),
            "ambiguous own tyre two: %s (%s, %s), left unchanged" % (TWO, S + "road\\road_225_45_17_li1.tyre", S + "road\\road_225_45_17_li2.tyre"),
            "missing own tyre none: %s (no file with a load index in the game), left unchanged" % NONE])
        self.assertEqual(tune.load_tyre(self.work, "front")["source"], NEW)

    def test_dry_run_says_would_change_and_writes_nothing(self):
        self.library("front", OLD)
        before = self.snapshot()
        self.assertEqual(self.cmd("--dry-run"), (0, "would change own tyre front: %s -> %s\n" % (OLD, NEW), ""))
        self.assertEqual(self.snapshot(), before)

    def test_a_locked_version_is_printed_as_locked_not_changed(self):
        self.state_file("tune_state.json", {"limiter": 1})
        self.state_file("versions/v01/tune_state.json", {tune.TYRE_KEY: choice((g(OLD), g(OLD)))})
        self.state_file("versions/v01/meta.json", {"locked": True})
        code, out, _ = self.cmd()
        self.assertEqual((code, out), (0, "ks_x / ax_x / v01: locked, not changed (%s -> %s)\n" % (OLD, NEW)))

    def test_a_second_run_prints_nothing_to_update(self):
        self.library("front", OLD)
        self.cmd()
        self.assertEqual(self.cmd(), (0, "nothing to update\n", ""))

    def test_without_the_package_it_is_an_error_line_with_exit_1(self):
        code, out, err = self.cmd(game=str(self.d / "none.kspkg"))
        self.assertEqual((code, out), (1, ""))
        self.assertRegex(err, r"^error: the game package .* was not found\n$")

    def test_a_positional_argument_prints_the_usage(self):
        code, out, _ = run_main(tune.main, ["tune.py", "tyres-update", "x"])
        self.assertEqual(code, 2)
        self.assertIn("tyres-update", out)


class TestStaleTyreFiles(World):
    """Files of an older game that are still extracted (a car's base, <work>/tyre_files) must not be found once the package is there."""

    def extracted(self, rel):
        return self.write(os.path.join(self.work, "ks_x", "base", rel), b"old", binary=True)

    def test_find_file_refuses_an_old_copy_the_package_does_not_list(self):
        self.extracted(OLD)
        self.write(os.path.join(self.work, "tyre_files", OLD), b"old", binary=True)
        with self.assertRaisesRegex(ValueError, "not found in"):
            tyre_sets.find_file(self.work, OLD, self.game)

    def test_find_file_still_finds_a_listed_file_and_the_old_copy_without_a_package(self):
        local = self.extracted(OLD)
        self.assertEqual(tyre_sets.find_file(self.work, OLD, str(self.d / "none.kspkg")), local)
        listed = self.extracted(NEW)
        self.assertEqual(tyre_sets.find_file(self.work, NEW.lower(), self.game), listed)

    def test_find_files_leaves_out_an_old_copy_and_extracts_the_new_file(self):
        self.extracted(OLD)
        found = tyre_sets.find_files(self.work, [OLD, NEW], self.game)
        self.assertEqual(list(found), [tyre_sets.norm(NEW)])
        self.assertTrue(found[tyre_sets.norm(NEW)].startswith(os.path.join(self.work, "tyre_files")))
        self.assertEqual(list(tyre_sets.find_files(self.work, [OLD], str(self.d / "none.kspkg"))), [tyre_sets.norm(OLD)])

    def test_available_tyres_offers_only_what_the_package_lists(self):
        self.extracted(OLD)
        self.write(os.path.join(self.work, "tyre_files", OLD), b"old", binary=True)
        files = [t["file"] for t in tune.available_tyres(self.work, self.game)]
        self.assertIn("road_235_35_19_li91", files)
        self.assertNotIn("road_235_35_19", files)
        self.assertIn("road_235_35_19", [t["file"] for t in tune.available_tyres(self.work, str(self.d / "none.kspkg"))])

    def test_an_own_tyre_of_a_stale_source_cannot_be_built_from_an_old_copy(self):
        self.extracted(OLD)
        self.library("front", OLD)
        with self.assertRaisesRegex(ValueError, "not found in"):
            tune.source_object(self.work, tune.load_tyre(self.work, "front"), "front", self.game)


if __name__ == "__main__":
    import unittest
    unittest.main()
