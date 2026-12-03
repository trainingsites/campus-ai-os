#!/usr/bin/env python3
"""Switch a campus from one edition of Campus AI OS to the edition installed now.

5.3.9. Field report (2026-11-24): an owner on the Education edition installed the Coach edition
and asked to update. The edition check stopped, as it should. The only way through was the
RENAME guard, which asks which edition the campus was SET UP with, so using it to switch meant
giving an untrue answer. A switch is now its own request with its own honest question.

  plan  --campus-root PATH     read-only: which edition the campus is, which one is installed,
                               every department name before and after, the skills the new
                               edition does not ship, the wiki folders, the job cards
  apply --campus-root PATH --snapshot NAME --confirm SWITCH
                               the switch. NAME is the undo snapshot this run took with
                               update_undo.py; SWITCH is the word the owner typed

What apply writes, in this order:
  1. .campus-os/registry.json  department names re-derived from the new edition
  2. dean/job-cards.md         only when the campus has none and the new edition ships them
  3. workspace.json            `pack`, and one line added to `edition_switches` (after the
                               registry, so the edition record flips only when that is done)
  4. dean/archive/edition-switch/{stamp}.md   a plain record of what changed (last: it exists
                               only when a switch happened)

What it never touches: folder names, department and manager folders, memory, tasks, work
diaries, wiki pages. Version stamps and the kernel kit belong to /update-workspace, which runs
them after this.

Which switches are allowed is declared by the edition being switched TO, in its pack.json ->
`edition_switch_from` (edition id -> its label and department names). An edition that declares
nothing accepts no switch. A campus that records no edition is matched to a declared edition by
its department names; no match is a refusal, never a guess.

Undo: update_undo.py restores registry.json and workspace.json, so "undo the last update" puts
the department names and the edition record back. The record file in dean/archive/ stays.

Rules: stdlib only. Never follows a link, never writes outside the campus root.
Exit: 0 done (plan: a switch is possible), 1 nothing to switch or a refusal (nothing written),
2 a bad option, 3 stopped partway.
"""
import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_department_entries as gde  # noqa: E402  (the one place department labels are decided)
import update_undo as uu  # noqa: E402  (the snapshot a switch must have)

SNAP_DIR = "dean/archive/update-undo"
NOTE_DIR = "dean/archive/edition-switch"
WORD = "SWITCH"


class Refused(Exception):
    pass


def load(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def safe(root, rel):
    cur = root
    for part in rel.split("/"):
        if part in ("", ".", ".."):
            raise Refused("unsafe path %r." % rel)
        cur = os.path.join(cur, part)
        if os.path.islink(cur):
            raise Refused("%s is a link; this tool never follows one." % rel)
    return cur


def campus_root(arg):
    root = os.path.abspath(arg)
    if not os.path.isdir(root) or os.path.islink(root):
        raise Refused("%s is not a folder." % arg)
    if not os.path.isfile(safe(root, "workspace.json")):
        raise Refused("%s has no workspace.json, so there is no campus here to switch." % arg)
    if not os.path.isfile(safe(root, ".campus-os/registry.json")):
        raise Refused("%s has no .campus-os/registry.json; run /update-workspace first." % arg)
    return root


def plugin_edition():
    try:
        pack = load(os.path.join(ROOT, "packs", "active.json")).get("active_pack")
    except (OSError, ValueError, AttributeError):
        pack = None
    path = os.path.join(ROOT, "packs", str(pack), "pack.json")
    if not isinstance(pack, str) or not os.path.isfile(path):
        raise Refused("this plugin does not name a readable edition (packs/active.json).")
    doc = load(path)
    return pack, doc, path


def campus_labels(reg):
    return {t.get("team"): t.get("label") for t in reg.get("teams", [])
            if isinstance(t, dict) and t.get("type") == "department"}


def match_source(labels, declared):
    """The declared edition whose department names this campus carries (one mismatch allowed: an
    owner's own rename). None when no declared edition fits, or when two fit."""
    hits = []
    for eid, spec in declared.items():
        names = (spec or {}).get("managers") or {}
        if not names:
            continue
        off = sum(1 for dep, name in names.items() if labels.get(dep) != name)
        if off <= 1:
            hits.append(eid)
    return hits[0] if len(hits) == 1 else None


def build_plan(root):
    pack, doc, pack_path = plugin_edition()
    ws = load(safe(root, "workspace.json"))
    if not isinstance(ws, dict):
        raise Refused("workspace.json is not a JSON object.")
    reg = load(safe(root, ".campus-os/registry.json"))
    if not isinstance(reg, dict) or not isinstance(reg.get("teams"), list):
        raise Refused(".campus-os/registry.json is not a registry (an object with a `teams` list). Nothing was changed.")
    labels = campus_labels(reg)
    if not any(dep in labels for dep in gde.EMP_DEPTS):
        raise Refused("this campus's registry lists no departments, so there is nothing to switch. "
                      "Run /update-workspace first. Nothing was changed.")
    declared = doc.get("edition_switch_from")
    declared = declared if isinstance(declared, dict) else {}
    recorded = ws.get("pack") if isinstance(ws.get("pack"), str) else None
    new_labels = gde.resolve_labels(pack_path)
    renames = sorted((dep, labels[dep], new_labels[dep]) for dep in gde.EMP_DEPTS
                     if dep in labels and labels[dep] != new_labels[dep])

    if recorded == pack:
        return {"status": "same", "why": "This campus is already the %s edition." % doc.get("label", pack)}
    if recorded is None and len([r for r in renames if r[0] in
                                 {m.get("id") for m in doc.get("managers", []) if isinstance(m, dict)}]) <= 1:
        return {"status": "same", "why": "This campus records no edition and its department names already match "
                "the %s edition. An ordinary update records the edition; there is nothing to switch."
                % doc.get("label", pack)}
    source = recorded if recorded else match_source(labels, declared)
    if source is None or source not in declared:
        was = recorded or "an edition this plugin cannot identify from the department names"
        raise Refused("switching to the %s edition from %s is not supported in this version. Nothing was changed. "
                      "To use the %s edition, start a new empty folder and run /campus-start there."
                      % (doc.get("label", pack), was, doc.get("label", pack)))

    roster, _systems = gde.collect()
    shipped = set().union(*[set(v) for v in roster.values()]) if roster else set()
    not_shipped = {}
    for t in reg.get("teams", []):
        if isinstance(t, dict) and t.get("type") == "department" and t.get("team") in gde.EMP_DEPTS:
            gone = sorted(n for n in (t.get("employees") or []) if n not in shipped)
            if gone:
                not_shipped[t["team"]] = gone
    wiki = os.path.join(root, "wiki")  # only listed, never written: a linked wiki folder is fine
    try:
        have = sorted(n for n in os.listdir(wiki) if os.path.isdir(os.path.join(wiki, n)) and not n.startswith("."))
    except OSError:
        have = []
    want = [c.get("category") for c in doc.get("wiki_taxonomy", []) if isinstance(c, dict) and c.get("category")]
    cards_src = os.path.join(ROOT, "packs", pack, "job-cards.md")
    cards_here = os.path.isfile(safe(root, "dean/job-cards.md"))
    return {
        "status": "switch",
        "from": source, "from_label": (declared[source] or {}).get("label") or source,
        "from_recorded": bool(recorded),
        "to": pack, "to_label": doc.get("label", pack),
        "renames": renames,
        "not_shipped": not_shipped,
        "wiki_have": have, "wiki_new": [c for c in want if c not in have],
        "wiki_unused": [c for c in have if c not in want],
        "job_cards": ("kept" if cards_here else "added") if os.path.isfile(cards_src) else
                     ("kept" if cards_here else "none"),
    }


def show_plan(p):
    print("EDITION SWITCH: %s -> %s" % (p["from_label"], p["to_label"]))
    if not p["from_recorded"]:
        print("  (this campus records no edition; %s is read from its department names)" % p["from_label"])
    print("Department names, now -> after:")
    for dep, old, new in p["renames"]:
        print("  %-16s %s -> %s" % (dep, old, new))
    if not p["renames"]:
        print("  (none change)")
    if p["not_shipped"]:
        print("Skills the %s edition does not ship (kept by name, no longer counted as staff):" % p["to_label"])
        for dep, names in sorted(p["not_shipped"].items()):
            print("  %-16s %s" % (dep, ", ".join(names)))
    print("Wiki: pages stay where they are.")
    if p["wiki_new"]:
        print("  new folders the %s edition files into: %s" % (p["to_label"], ", ".join(p["wiki_new"])))
    if p["wiki_unused"]:
        print("  folders you have that it does not file into: %s" % ", ".join(p["wiki_unused"]))
    print("Job cards: " + {"added": "the %s edition's default job cards are added (you have none)." % p["to_label"],
                           "kept": "your own job cards file is kept as it is.",
                           "none": "this edition ships none."}[p["job_cards"]])
    print("Not changed: folder names, department folders, memory, tasks, work diaries, wiki pages.")


def note_text(p, stamp, os_version):
    out = ["# Edition switch: %s to %s" % (p["from_label"], p["to_label"]), "",
           "Date: %s-%s-%s. Campus AI OS %s. Undo snapshot: `%s/%s`."
           % (stamp[:4], stamp[4:6], stamp[6:8], os_version, SNAP_DIR, p["snapshot"]),
           "", "To reverse this, say \"undo the last update\" before any later update.", "",
           "## Department names", "", "| Department | Before | After |", "|---|---|---|"]
    out += ["| %s | %s | %s |" % r for r in p["renames"]] or ["| (none changed) | | |"]
    if p["not_shipped"]:
        out += ["", "## Skills the new edition does not ship", "",
                "Kept by name in the registry, no longer counted as staff."]
        out += ["- %s: %s" % (dep, ", ".join(names)) for dep, names in sorted(p["not_shipped"].items())]
    out += ["", "## Wiki", "", "No page was moved."]
    if p["wiki_new"]:
        out.append("- New pages are now filed into: %s." % ", ".join(p["wiki_new"]))
    if p["wiki_unused"]:
        out.append("- Folders the new edition does not file into (your pages are still there): %s."
                   % ", ".join(p["wiki_unused"]))
    out += ["- To move pages, ask your chief of staff for one folder at a time.", "",
            "## Not changed", "", "Folder names, department folders, memory, tasks, work diaries.", ""]
    return "\n".join(out)


def check_snapshot(root, name):
    """The snapshot must be the one this run just took: the newest, still open, not sealed, and
    holding the registry and the edition record exactly as they are now. Anything else and
    "undo the last update" could not put this switch back (review, 2026-11-24)."""
    how = "Take a new one now (update_undo.py snapshot) and pass the name it prints."
    rec = uu.read_record(root, name)
    if rec is None:
        raise Refused("no undo snapshot named %s. A switch never runs without a way back. %s" % (name, how))
    names = uu.snapshot_names(root)
    if rec.get("undone") or rec.get("sealed") or not names or names[-1] != name:
        raise Refused("snapshot %s is from an earlier update, not this run, so undo could not reverse the switch. %s"
                      % (name, how))
    for rel in (".campus-os/registry.json", "workspace.json"):
        if rel not in rec["files"] or rec["files"][rel] != uu.state(root, rel):
            raise Refused("%s changed after snapshot %s was taken, so an update is already part-way through on this "
                          "campus. Finish that update and seal it, or say \"undo the last update\", then ask for the "
                          "switch again. Do not take a second snapshot on top of an open one." % (rel, name))


def cmd_apply(root, snapshot, confirm):
    if confirm != WORD:
        raise Refused("the word %s was not given. Only the owner typing it starts a switch." % WORD)
    if not snapshot or "/" in snapshot or "\\" in snapshot or snapshot.startswith("."):
        raise Refused("name the undo snapshot this run took (update_undo.py snapshot prints it).")
    check_snapshot(root, snapshot)
    p = build_plan(root)
    if p["status"] != "switch":
        print("NOTHING TO SWITCH: " + p["why"])
        return 1
    p["snapshot"] = snapshot
    show_plan(p)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    try:
        os_version = load(os.path.join(ROOT, ".claude-plugin", "plugin.json")).get("version")  # platform-literal-ok
    except (OSError, ValueError, AttributeError):
        os_version = None
    if not os_version:
        try:
            os_version = load(os.path.join(ROOT, ".codex-plugin", "plugin.json")).get("version")
        except (OSError, ValueError, AttributeError):
            os_version = "unknown"

    # Every path this writes is checked before the first write, so a link stops it with nothing done.
    note_rel = "%s/%s.md" % (NOTE_DIR, stamp)
    note = safe(root, note_rel)
    cards_dst = safe(root, "dean/job-cards.md")
    ws_path = safe(root, "workspace.json")
    tmp = ws_path + ".switch-tmp"
    done = []
    try:
        r = subprocess.run([sys.executable, "-I", "-B", os.path.join(ROOT, "tools", "gen_department_entries.py"),
                            "--campus", root, "--confirm-switch", WORD, "--switch-snapshot", snapshot],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        if r.returncode != 0:
            raise Refused("the org chart could not be re-derived: " + (r.stdout + r.stderr).strip()[-400:])
        done.append("department names")
        # The org-chart tool's own lines (LISTED TWICE, orphans, collisions) are the owner's to hear.
        print("Org chart:")
        for line in r.stdout.splitlines():
            print("  " + line)
        if p["job_cards"] == "added":
            os.makedirs(os.path.dirname(cards_dst), exist_ok=True)
            shutil.copyfile(os.path.join(ROOT, "packs", p["to"], "job-cards.md"), cards_dst)
            done.append("job cards")
        ws = load(ws_path)
        log = ws.get("edition_switches") if isinstance(ws.get("edition_switches"), list) else []
        log.append({"from": p["from"], "to": p["to"], "date": stamp, "os_version": os_version, "record": note_rel})
        ws["pack"] = p["to"]
        ws["edition_switches"] = log
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(ws, f, indent=2, ensure_ascii=False)
            f.write("\n")
        os.replace(tmp, ws_path)
        done.append("edition record")
    except (OSError, ValueError, Refused, subprocess.SubprocessError) as e:
        try:
            if os.path.isfile(tmp):
                os.remove(tmp)  # this run's own temp file, nothing of the owner's
        except OSError:
            pass
        print("STOPPED PARTWAY: %s" % e)
        print("Done before it stopped: %s." % (", ".join(done) or "nothing"))
        print("The edition record was not changed. Run `update_undo.py undo` to put back what was written.")
        return 3
    # The record is written last: it says a switch happened, so it exists only when one did.
    try:
        os.makedirs(os.path.dirname(note), exist_ok=True)
        with open(note, "x", encoding="utf-8", newline="\n") as f:
            f.write(note_text(p, stamp, os_version))
        print("SWITCHED to the %s edition. Record: %s" % (p["to_label"], note_rel))
    except OSError as e:
        print("SWITCHED to the %s edition." % p["to_label"])
        print("NOTE: the record file %s could not be written (%s). The switch itself is complete." % (note_rel, e))
    print("Next: /update-workspace carries on with the kernel kit and the version stamps.")
    return 0


def main():
    ap = argparse.ArgumentParser(description="Switch a campus to the edition installed now.")
    ap.add_argument("cmd", choices=("plan", "apply"))
    ap.add_argument("--campus-root", required=True)
    ap.add_argument("--snapshot")
    ap.add_argument("--confirm")
    try:
        a = ap.parse_args()
    except SystemExit:
        sys.exit(2)
    try:
        root = campus_root(a.campus_root)
        if a.cmd == "plan":
            p = build_plan(root)
            if p["status"] != "switch":
                print("NOTHING TO SWITCH: " + p["why"])
                sys.exit(1)
            show_plan(p)
            print("Nothing was written. A switch needs an undo snapshot and the owner's typed word %s." % WORD)
            sys.exit(0)
        sys.exit(cmd_apply(root, a.snapshot, a.confirm))
    except Refused as e:
        print("REFUSED: %s" % e)
        sys.exit(1)
    except (OSError, ValueError, AttributeError, TypeError) as e:
        print("REFUSED: could not read the campus or the plugin (%s). Nothing was changed." % e)
        sys.exit(1)


if __name__ == "__main__":
    main()
