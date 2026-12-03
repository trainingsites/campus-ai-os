# Campus AI OS kernel

The kernel of an AI-staffed business - the active niche pack (`packs/active.json`, its `identity.business_noun`) says which kind; the default pack is education: a chief of staff (Dean), a team directory, seat rules for multiple clients, and the onboarding that founds a campus. This tree is the authoring source; buyers install the packaged `.zip`.

## Install and first run

1. Install the plugin.
   - **Claude desktop app (Claude Code is its Code tab, the recommended place to work):** open the plugin
     settings and add the zip you downloaded, still zipped. The menu name has moved between app versions;
     look for the option to add or upload a plugin.
   - **Codex:** see `CODEX-INSTALL.md`.
2. Create an empty folder for your campus and open it (or connect it) in your session.
3. Say `/campus-start`.

Get the plugin, the guides and each new version at https://trainingsites.io/. The kernel source is public at https://github.com/trainingsites/campus-ai-os for reading; it is not the install route. This file is the authoring README that ships inside the artifact.

`QUICKSTART.md` walks the first ten minutes. `PLATFORM.md` explains host detection. `CODEX-INSTALL.md` covers the Codex path.

**Help and support:** questions, setup help and bug reports go to the TrainingSites community (https://trainingsites.io/members/). Security problems: follow `SECURITY.md`, never a public post.

## What is in the tree

| Path | Purpose |
|---|---|
| `skills/` | Every skill the kernel ships, one folder each |
| `commands/` | Slash-command entry points |
| `campus-map/` | Generator for the Campus Map dashboard |
| `contracts/` | Machine-readable contract, regenerated at cut |
| `packs/` | Niche packs (education ships by default) |
| `templates/` | Files written into a new campus |
| `tools/` | Packager, doctor, seat resolver, validators |
| `tests/` | Fixtures; not shipped |

## What it touches

See `SECURITY.md`. The short version: everything inside the connected campus folder, nothing outside it, and no network beyond web fonts for the map page.

## Releasing

`tests/run-tests.sh` must print PASS. `python3 tools/package.py` refuses to cut unless every version home agrees, the conformance gate and contract are current, and `CHANGELOG.md` carries an entry for the version. The hash lands in `PACKAGE.json`; cite that file, never retype a hash. The Cowork cold install is the release gate before the archive is published.
