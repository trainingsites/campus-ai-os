"""5.3.9: edition switch, reading the plugin's own version, and the first Windows update of 5.3.8.

Field reports (2026-11-24): an owner on the Education edition installed the Coach edition and
could only get through by answering the RENAME guard untruthfully; the same owner was then told
"up to date" by an assistant that had read the version from a memory note and the campus's own
kit copy; and the first clean Windows update left the old work diary line shape in place.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KERNEL = Path(os.environ.get("KERNEL_SRC") or Path(__file__).resolve().parents[1])


def read(rel):
    return (KERNEL / rel).read_text(encoding="utf-8")


def flat(rel):
    return " ".join(read(rel).split())


def run(tree, tool, *args):
    return subprocess.run([sys.executable, "-I", "-B", str(Path(tree) / "tools" / tool), *args],
                          capture_output=True, text=True, timeout=180)


def tree_hash(root):
    h = hashlib.sha256()
    for base, dirs, files in os.walk(root):
        dirs.sort()
        for name in sorted(files):
            p = Path(base) / name
            h.update(str(p.relative_to(root)).encode())
            h.update(p.read_bytes())
    return h.hexdigest()


class SwitchBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="switch539-"))
        cls.coach = cls.tmp / "coach-src"
        p = run(KERNEL, "build_niche.py", "--pack", "coach", "--assemble", str(cls.coach))
        assert p.returncode == 0, p.stdout + p.stderr
        # a pack that ships job cards (the paid coach build adds this file; the public tree has none)
        (cls.coach / "packs" / "coach" / "job-cards.md").write_text("# Default job cards\n\n## A card\n", encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def campus(self, pack="education", labels_from=None, cards=None):
        """A campus whose registry carries the department names of `labels_from` (a tree)."""
        root = Path(tempfile.mkdtemp(prefix="campus-", dir=self.tmp))
        (root / ".campus-os").mkdir()
        (root / "dean").mkdir()
        (root / "wiki" / "offers").mkdir(parents=True)
        (root / "wiki" / "offers" / "page.md").write_text("an owner page\n", encoding="utf-8")
        (root / "education-manager").mkdir()
        (root / "education-manager" / "notes.md").write_text("owner notes\n", encoding="utf-8")
        shutil.copy((labels_from or KERNEL) / "templates" / "registry.json", root / ".campus-os" / "registry.json")
        ws = {"version": "5.3.8"}
        if pack:
            ws["pack"] = pack
        (root / "workspace.json").write_text(json.dumps(ws), encoding="utf-8")
        if cards is not None:
            (root / "dean" / "job-cards.md").write_text(cards, encoding="utf-8")
        return root

    def snapshot(self, tree, root):
        p = run(tree, "update_undo.py", "snapshot", "--campus-root", str(root))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return [l.split()[1] for l in p.stdout.splitlines() if l.startswith("SNAPSHOT")][0]

    def depts(self, root):
        reg = json.loads((root / ".campus-os" / "registry.json").read_text(encoding="utf-8"))
        return {t["team"]: t for t in reg["teams"] if t.get("type") == "department"}


class EditionSwitch(SwitchBase):
    def test_plan_is_read_only_and_lists_every_rename(self):
        root = self.campus()
        before = tree_hash(root)
        p = run(self.coach, "edition_switch.py", "plan", "--campus-root", str(root))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(before, tree_hash(root), "plan wrote something")
        self.assertIn("EDITION SWITCH: Education -> Professional Coach", p.stdout)
        self.assertIn("Teaching -> Sessions & Programs", p.stdout)
        self.assertIn("class-manager", p.stdout)
        self.assertIn("Nothing was written", p.stdout)

    def test_apply_needs_the_typed_word_and_a_snapshot(self):
        root = self.campus()
        name = self.snapshot(self.coach, root)
        before = tree_hash(root)
        for args in (("--confirm", "SWITCH"), ("--confirm", "SWITCH", "--snapshot", "20000101T000000Z"),
                     ("--snapshot", name), ("--snapshot", name, "--confirm", "yes"),
                     ("--snapshot", name, "--confirm", "switch"), ("--snapshot", name, "--confirm", "RENAME"),
                     ("--snapshot", "../" + name, "--confirm", "SWITCH")):
            p = run(self.coach, "edition_switch.py", "apply", "--campus-root", str(root), *args)
            self.assertEqual(p.returncode, 1, (args, p.stdout))
            self.assertIn("REFUSED", p.stdout, args)
            self.assertEqual(before, tree_hash(root), args)

    def test_apply_switches_and_undo_puts_it_back(self):
        root = self.campus()
        reg_before = (root / ".campus-os" / "registry.json").read_bytes()
        n_before = len(json.loads(reg_before)["teams"])
        name = self.snapshot(self.coach, root)
        p = run(self.coach, "edition_switch.py", "apply", "--campus-root", str(root), "--snapshot", name, "--confirm", "SWITCH")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        ws = json.loads((root / "workspace.json").read_text(encoding="utf-8"))
        self.assertEqual(ws["pack"], "coach")
        self.assertEqual(ws["version"], "5.3.8", "the switch never stamps a version")
        self.assertEqual([(s["from"], s["to"]) for s in ws["edition_switches"]], [("education", "coach")])
        self.assertTrue((root / ws["edition_switches"][0]["record"]).is_file())
        d = self.depts(root)
        self.assertEqual(d["education"]["label"], "Sessions & Programs")
        self.assertEqual(d["community"]["label"], "Client Care")
        # skills the coach edition does not ship: kept by name, never counted, never "owner-added"
        self.assertEqual(d["education"]["employees_not_shipped"], ["class-manager", "lesson-planner"])
        self.assertNotIn("class-manager", d["education"]["employees"])
        self.assertFalse(d["education"].get("employees_added"))
        self.assertEqual(len(json.loads((root / ".campus-os" / "registry.json").read_text())["teams"]), n_before,
                         "no registry entry is deleted")
        # never touched
        self.assertEqual((root / "wiki" / "offers" / "page.md").read_text(), "an owner page\n")
        self.assertTrue((root / "education-manager" / "notes.md").is_file())
        self.assertEqual((root / "dean" / "job-cards.md").read_text(encoding="utf-8").splitlines()[0], "# Default job cards")
        self.assertEqual(run(self.coach, "gen_department_entries.py", "--check", "--campus", str(root)).returncode, 0)
        # a second ordinary org-chart pass keeps the parked names parked
        self.assertEqual(run(self.coach, "gen_department_entries.py", "--campus", str(root)).returncode, 0)
        self.assertEqual(self.depts(root)["education"]["employees_not_shipped"], ["class-manager", "lesson-planner"])
        self.assertFalse(self.depts(root)["education"].get("employees_added"))
        # nothing left to switch
        p = run(self.coach, "edition_switch.py", "plan", "--campus-root", str(root))
        self.assertEqual(p.returncode, 1)
        self.assertIn("NOTHING TO SWITCH", p.stdout)
        # undo
        self.assertEqual(run(self.coach, "update_undo.py", "seal", "--campus-root", str(root), "--snapshot", name).returncode, 0)
        u = run(self.coach, "update_undo.py", "undo", "--campus-root", str(root))
        self.assertEqual(u.returncode, 0, u.stdout + u.stderr)
        self.assertEqual(json.loads((root / "workspace.json").read_text(encoding="utf-8")), {"version": "5.3.8", "pack": "education"})
        self.assertEqual((root / ".campus-os" / "registry.json").read_bytes(), reg_before)

    def test_only_this_runs_own_snapshot_is_accepted(self):
        # review 2026-11-24: any existing snapshot was accepted, and undo then had nothing to undo
        import time
        root = self.campus()
        old = self.snapshot(self.coach, root)
        self.assertEqual(run(self.coach, "update_undo.py", "seal", "--campus-root", str(root), "--snapshot", old).returncode, 0)
        before = tree_hash(root)
        p = run(self.coach, "edition_switch.py", "apply", "--campus-root", str(root), "--snapshot", old, "--confirm", "SWITCH")
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("from an earlier update", p.stdout)
        self.assertEqual(before, tree_hash(root))
        time.sleep(1.1)
        mid = self.snapshot(self.coach, root)
        time.sleep(1.1)
        new = self.snapshot(self.coach, root)
        p = run(self.coach, "edition_switch.py", "apply", "--campus-root", str(root), "--snapshot", mid, "--confirm", "SWITCH")
        self.assertEqual(p.returncode, 1, p.stdout)  # open, but not the newest
        # the registry changed after the newest snapshot was taken
        regp = root / ".campus-os" / "registry.json"
        regp.write_text(regp.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        p = run(self.coach, "edition_switch.py", "apply", "--campus-root", str(root), "--snapshot", new, "--confirm", "SWITCH")
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("changed after snapshot", p.stdout)
        self.assertEqual(json.loads((root / "workspace.json").read_text(encoding="utf-8"))["pack"], "education")
        # the org-chart tool holds the same gate: the word alone, or a stale name, does not switch
        for extra in (("--confirm-switch", "SWITCH"), ("--confirm-switch", "SWITCH", "--switch-snapshot", old),
                      ("--confirm-switch", "SWITCH", "--switch-snapshot", mid)):
            p = run(self.coach, "gen_department_entries.py", "--campus", str(root), *extra)
            self.assertEqual(p.returncode, 3, (extra, p.stdout))
        self.assertNotIn("confirm-switch", run(self.coach, "gen_department_entries.py", "--help").stdout)

    def test_switch_then_upgrade_under_one_snapshot_is_one_undo(self):
        # a campus that records no edition (pre-5.3.5), an owner rename, an owner department and team
        root = self.campus(pack=None)
        regp = root / ".campus-os" / "registry.json"
        reg = json.loads(regp.read_text(encoding="utf-8"))
        for t in reg["teams"]:
            if t.get("team") == "sales":
                t["label"] = "Revenue"
            if t.get("team") == "marketing":
                t["employees_added"] = ["my-own-helper"]
        reg["teams"].append({"team": "caf\u00e9", "type": "department", "department": "caf\u00e9",
                             "label": "Caf\u00e9 \u2013 \u00c9tudes", "status": "active", "employees": ["se\u00f1or-helper"]})
        regp.write_text(json.dumps(reg, ensure_ascii=False), encoding="utf-8")
        (root / "workspace.json").write_text(json.dumps({"version": "5.2.18", "mine": "kept"}), encoding="utf-8")
        ws_before, reg_before = (root / "workspace.json").read_bytes(), regp.read_bytes()
        name = self.snapshot(self.coach, root)
        p = run(self.coach, "edition_switch.py", "apply", "--campus-root", str(root), "--snapshot", name, "--confirm", "SWITCH")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("Org chart:", p.stdout)
        d = self.depts(root)
        self.assertEqual(d["marketing"]["employees_added"], ["my-own-helper"])
        self.assertEqual(d["caf\u00e9"]["label"], "Caf\u00e9 \u2013 \u00c9tudes", "owner text survives byte for byte in meaning")
        self.assertEqual(d["caf\u00e9"]["employees"], ["se\u00f1or-helper"])
        # the rest of the upgrade, same snapshot: kit, then the version stamp
        self.assertEqual(run(self.coach, "kernel_kit.py", "install", "--campus-root", str(root)).returncode, 0)
        ws = json.loads((root / "workspace.json").read_text(encoding="utf-8"))
        ws["version"] = "5.3.9"
        (root / "workspace.json").write_text(json.dumps(ws), encoding="utf-8")
        self.assertEqual(run(self.coach, "update_undo.py", "seal", "--campus-root", str(root), "--snapshot", name).returncode, 0)
        u = run(self.coach, "update_undo.py", "undo", "--campus-root", str(root))
        self.assertEqual(u.returncode, 0, u.stdout + u.stderr)
        self.assertEqual((root / "workspace.json").read_bytes(), ws_before)
        self.assertEqual(regp.read_bytes(), reg_before)
        self.assertFalse((root / ".campus-os" / "kernel").exists(), "the kit this update brought is moved away")

    def test_byte_order_mark_and_non_ascii_survive_under_a_non_utf8_locale(self):
        root = self.campus()
        regp = root / ".campus-os" / "registry.json"
        reg = json.loads(regp.read_text(encoding="utf-8"))
        reg["teams"].append({"team": "atelier", "type": "department", "department": "atelier",
                             "label": "Atelier \u00e9t\u00e9 \u201cA\u201d", "status": "active", "employees": []})
        regp.write_bytes(b"\xef\xbb\xbf" + json.dumps(reg, ensure_ascii=False).encode("utf-8"))
        (root / "workspace.json").write_bytes(b"\xef\xbb\xbf" + b'{"version": "5.3.8", "pack": "education"}')
        # -X utf8=0 with a C locale: open() without encoding= is ASCII, as cp1252 is on Windows.
        # (LC_ALL=C alone turns Python's UTF-8 mode ON, which would hide the defect.)
        env = dict(os.environ, LC_ALL="C", LANG="C", PYTHONIOENCODING="")
        probe = subprocess.run([sys.executable, "-I", "-X", "utf8=0", "-c",
                                "import locale;print(locale.getpreferredencoding(False))"],
                               capture_output=True, text=True, env=env).stdout.strip().lower().replace("-", "")
        self.assertNotIn("utf8", probe, "this test needs a non-UTF-8 default encoding to prove anything")
        def go(tool, *args):
            return subprocess.run([sys.executable, "-I", "-B", "-X", "utf8=0", str(self.coach / "tools" / tool), *args],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180, env=env)
        # an ordinary org-chart run still sees the recorded edition through the byte-order mark
        self.assertEqual(go("gen_department_entries.py", "--campus", str(root)).returncode, 3)
        snap = go("update_undo.py", "snapshot", "--campus-root", str(root))
        name = [l.split()[1] for l in snap.stdout.splitlines() if l.startswith("SNAPSHOT")][0]
        rec = json.loads((root / "dean/archive/update-undo" / name / "UNDO.json").read_text(encoding="utf-8"))
        self.assertEqual(rec["pack_before"], "education")
        p = go("edition_switch.py", "apply", "--campus-root", str(root), "--snapshot", name, "--confirm", "SWITCH")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.depts(root)["atelier"]["label"], "Atelier \u00e9t\u00e9 \u201cA\u201d")

    def test_malformed_registry_is_refused_without_a_traceback(self):
        for body in ("[]", "null", "{}", '{"teams": {}}'):
            root = self.campus()
            (root / ".campus-os" / "registry.json").write_text(body, encoding="utf-8")
            p = run(self.coach, "edition_switch.py", "plan", "--campus-root", str(root))
            self.assertEqual(p.returncode, 1, (body, p.stdout, p.stderr))
            self.assertIn("REFUSED", p.stdout, body)
            self.assertNotIn("Traceback", p.stdout + p.stderr, body)

    def test_a_link_in_the_way_stops_before_the_first_write(self):
        root = self.campus()
        (root / "dean" / "archive").mkdir()
        target = Path(tempfile.mkdtemp(prefix="elsewhere-", dir=self.tmp))
        try:
            os.symlink(target, root / "dean" / "archive" / "edition-switch")
        except (OSError, NotImplementedError):
            self.skipTest("no symlinks here")
        name = self.snapshot(self.coach, root)
        reg_before = (root / ".campus-os" / "registry.json").read_bytes()
        p = run(self.coach, "edition_switch.py", "apply", "--campus-root", str(root), "--snapshot", name, "--confirm", "SWITCH")
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertEqual((root / ".campus-os" / "registry.json").read_bytes(), reg_before)
        self.assertEqual(list(target.iterdir()), [])
        self.assertFalse((root / "dean" / "job-cards.md").exists())

    def test_owners_own_job_cards_are_never_overwritten(self):
        root = self.campus(cards="# mine\n")
        name = self.snapshot(self.coach, root)
        p = run(self.coach, "edition_switch.py", "apply", "--campus-root", str(root), "--snapshot", name, "--confirm", "SWITCH")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("your own job cards file is kept", p.stdout)
        self.assertEqual((root / "dean" / "job-cards.md").read_text(encoding="utf-8"), "# mine\n")

    def test_campus_that_records_no_edition_is_matched_by_its_department_names(self):
        root = self.campus(pack=None)
        p = run(self.coach, "edition_switch.py", "plan", "--campus-root", str(root))
        self.assertEqual(p.returncode, 0, p.stdout)
        self.assertIn("records no edition", p.stdout)
        self.assertIn("EDITION SWITCH: Education -> Professional Coach", p.stdout)

    def test_unknown_or_undeclared_source_edition_is_refused(self):
        # recorded as an edition the coach pack does not accept
        root = self.campus(pack="professor")
        before = tree_hash(root)
        p = run(self.coach, "edition_switch.py", "plan", "--campus-root", str(root))
        self.assertEqual(p.returncode, 1)
        self.assertIn("REFUSED", p.stdout)
        self.assertIn("not supported", p.stdout)
        # no edition recorded and department names no declared edition carries
        root2 = self.campus(pack=None)
        regp = root2 / ".campus-os" / "registry.json"
        reg = json.loads(regp.read_text(encoding="utf-8"))
        for t in reg["teams"]:
            if t.get("type") == "department":
                t["label"] = "Something " + t["team"]
        regp.write_text(json.dumps(reg), encoding="utf-8")
        p = run(self.coach, "edition_switch.py", "plan", "--campus-root", str(root2))
        self.assertEqual(p.returncode, 1)
        self.assertIn("REFUSED", p.stdout)
        self.assertEqual(before, tree_hash(root))

    def test_same_edition_is_nothing_to_switch(self):
        for pack in ("education", None):
            root = self.campus(pack=pack)
            p = run(KERNEL, "edition_switch.py", "plan", "--campus-root", str(root))
            self.assertEqual(p.returncode, 1, p.stdout)
            self.assertIn("NOTHING TO SWITCH", p.stdout)

    def test_switching_back_brings_the_skills_back(self):
        root = self.campus()
        name = self.snapshot(self.coach, root)
        self.assertEqual(run(self.coach, "edition_switch.py", "apply", "--campus-root", str(root),
                             "--snapshot", name, "--confirm", "SWITCH").returncode, 0)
        self.assertEqual(run(self.coach, "update_undo.py", "seal", "--campus-root", str(root), "--snapshot", name).returncode, 0)
        import time
        time.sleep(1.1)  # snapshot names are to the second
        name2 = self.snapshot(KERNEL, root)
        p = run(KERNEL, "edition_switch.py", "apply", "--campus-root", str(root), "--snapshot", name2, "--confirm", "SWITCH")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        d = self.depts(root)
        self.assertEqual(d["education"]["label"], "Teaching")
        self.assertIn("class-manager", d["education"]["employees"])
        self.assertFalse(d["education"].get("employees_not_shipped"))
        ws = json.loads((root / "workspace.json").read_text(encoding="utf-8"))
        self.assertEqual([(s["from"], s["to"]) for s in ws["edition_switches"]], [("education", "coach"), ("coach", "education")])

    def test_ordinary_org_chart_run_still_refuses_another_edition(self):
        root = self.campus()
        before = tree_hash(root)
        p = run(self.coach, "gen_department_entries.py", "--campus", str(root))
        self.assertEqual(p.returncode, 3, p.stdout)
        p = run(self.coach, "gen_department_entries.py", "--campus", str(root), "--confirm-switch", "yes")
        self.assertEqual(p.returncode, 3, p.stdout)
        self.assertEqual(before, tree_hash(root))

    def test_declared_names_equal_the_other_packs_own(self):
        packs = {n: json.loads(read("packs/%s/pack.json" % n)) for n in ("education", "coach", "professor")}
        self.assertNotIn("edition_switch_from", packs["professor"], "professor reuses department ids with other meanings")
        for to, src in (("coach", "education"), ("education", "coach")):
            spec = packs[to]["edition_switch_from"]
            self.assertEqual(list(spec), [src])
            self.assertEqual(spec[src]["label"], packs[src]["label"])
            self.assertEqual(spec[src]["managers"], {m["id"]: m["display_name"] for m in packs[src]["managers"]})

    def test_owner_department_listing_a_kernel_skill_is_named(self):
        root = self.campus()
        regp = root / ".campus-os" / "registry.json"
        reg = json.loads(regp.read_text(encoding="utf-8"))
        reg["teams"].append({"team": "students", "type": "department", "department": "students", "label": "Students",
                             "status": "active", "employees": ["class-manager"], "permission": "draft-only"})
        regp.write_text(json.dumps(reg), encoding="utf-8")
        p = run(KERNEL, "gen_department_entries.py", "--campus", str(root))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("LISTED TWICE", p.stdout)
        self.assertIn("class-manager", p.stdout)
        self.assertIn("students", self.depts(root), "the owner's own department is kept")


class SwitchInTheSkill(unittest.TestCase):
    def test_switch_route_is_named_and_never_offered_unasked(self):
        skill = read("skills/update-workspace/SKILL.md")
        self.assertIn('do `additions.md` -> "Edition switch" in place of the edition check below. Never offer a switch the owner did not ask for by name.', skill)
        self.assertLess(skill.index("Switch my campus to"), skill.index("Edition check - first"))
        add = read("skills/update-workspace/references/additions.md")
        for line in ("One snapshot covers the whole run, the switch and the upgrade after it: never take a second one, and never pass a name from an earlier update or from `list`.",
                     "Never carry on as an ordinary update from a switch request that named another edition.",
                     "Never pick the one that makes the versions match.",
                     "Only the word SWITCH carries on. A button press, \"yes\", \"ok\" or \"go\" does not. Never offer SWITCH as a button or a default.",
                     "Never on \"update my campus\", never offered as a button, never started by this skill on its own.",
                     "It refuses without a snapshot from this run.",
                     "Never start a switch from this message.",
                     "rename or move a folder, move or re-file a wiki page, delete a registry entry, overwrite an existing `dean/job-cards.md`"):
            self.assertIn(line, add, line)
        self.assertLess(add.index("**Plan, zero writes.**"), add.index("**Ask for the typed word.**"))
        self.assertLess(add.index("**Ask for the typed word.**"), add.index("**Backup question and snapshot.**"))
        self.assertLess(add.index("**Backup question and snapshot.**"), add.index("5. **Apply.**"))

    def test_quickstart_names_the_switch(self):
        q = flat("QUICKSTART.md")
        self.assertIn("switch my campus to the coach edition", q)
        self.assertIn("An ordinary update never changes your edition.", q)

    def test_switch_tool_is_not_in_the_campus_kit(self):
        man = json.loads(read("tools/kit-manifest.json"))
        self.assertNotIn("tools/edition_switch.py", man["files"])


class VersionIsReadNeverRecalled(unittest.TestCase):
    def test_skill_names_the_only_version_source(self):
        skill = read("skills/update-workspace/SKILL.md")
        for line in ("`OS_VERSION` comes from the installed plugin's own manifest, opened in this run; say the full path of the file you read.",
                     "Never take it from a memory note, a daily note, the work diary, a download folder or `.campus-os/kernel/` (that is the campus's own copy from the last update, not the plugin).",
                     "If no plugin manifest can be opened: stop with zero writes, never say \"up to date\", and say so",
                     "said only with the manifest path you read.",
                     "never `completed` for an upgrade that did not run."):
            self.assertIn(line, skill, line)

    def test_additions_and_platform_say_where_the_plugin_is_and_is_not(self):
        add = read("skills/update-workspace/references/additions.md")
        self.assertIn("## Reading the plugin version (5.3.9, Step 0, every run)", add)
        self.assertIn("comparing the campus with its own kit always passes", add)
        self.assertIn("Do not say \"up to date\" and do not guess.", add)
        plat = read("PLATFORM.md")
        self.assertIn("%LOCALAPPDATA%", plat)
        self.assertIn("Identify the plugin by the manifest's `name`, never by a folder name.", plat)

    def test_command_no_longer_reads_as_a_plugin_check(self):
        cmd = read("commands/update-workspace.md")
        self.assertNotIn("Check workspace for available updates", cmd)
        self.assertIn("This checks the campus folder, not whether a newer plugin exists.", cmd)


class FirstWindowsUpdate(unittest.TestCase):
    def test_diary_seat_field_second_app_rules_and_listed_twice(self):
        add = read("skills/update-workspace/references/additions.md")
        self.assertIn("<!-- campus-os:diary-seat -->", add)
        self.assertIn("Never edit that file to match the seat tool.", add)
        self.assertIn("When item 12's org-chart tool prints `LISTED TWICE`", add)

    def test_context_list_carries_rhythm_and_calendar(self):
        ctx = read("templates/context-files.md")
        self.assertIn("| `business-rhythm.md` |", ctx)
        self.assertIn("`{campus_root}/email-desk-team/calendar.json`", ctx)
        files = json.loads(read("contracts/campus.json"))["context_aliases"]["files"]
        self.assertIn("business-rhythm.md", [f["canonical"] for f in files])

    def test_a_card_stops_where_it_says(self):
        for rel in ("templates/dean-CLAUDE.md", "templates/dean-CODEX.md"):
            self.assertIn('the job stops where the card\'s own "Stops for you" line says', flat(rel), rel)


if __name__ == "__main__":
    unittest.main()
