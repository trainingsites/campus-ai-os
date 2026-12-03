# Campus AI OS  -  Quickstart

**What this is:** the kernel of your AI-staffed business - the kind of business is set by the active niche pack (`packs/active.json` names it; its `identity.business_noun` is the word the campus uses, "education business" in the default pack). A small,
safe chief of staff (Dean), a team directory, and an onboarding that gets you
real work in about 10 minutes - a founding, not a form. Your installed version is in the plugin manifest and `workspace.json`.

## Install (once)

1. Add this plugin from the zip you downloaded. Leave it zipped. In the **Claude desktop
   app** (Claude Code is its Code tab, and is the recommended place to work), open the
   plugin settings and add the zip there; the menu name has moved between app versions, so
   look for the option to add or upload a plugin. In **Codex**, follow `CODEX-INSTALL.md`.
2. Create an empty folder for your campus and open it (or connect it) in your session.
3. Say: **/campus-start**

**Claude Code will ask before it runs a command.** Setup, updates and the health check run small
checks that ship inside this plugin. Approve them as they come, or set the permission mode to
allow edits and commands for this session so setup runs without stopping.

## What happens next

- **/campus-start**  -  meet your chief of staff (name them what you like - Dean
  is the default), then pick how to set up:
  - **Full onboarding (the default, ~25-30 min)**  -  a proper sit-down about your
    business, audience, offers, goals, tools, and voice. Every core file ends up
    sounding like you, so your first work comes out sharp.
  - **Quick start (~10 min)**  -  four questions, then real work right now; the rest
    fills in as you go.
- **/full-onboarding**  -  the full sit-down, any time. Resumable and
  non-destructive: it picks up at the first unfinished file and never re-asks
  what you've already done. (Quick-start users run this whenever they're ready.)
- **/campus-first-win**  -  your team produces its first real deliverable
  (your pick from a short list; when your edition ships default job cards, the first
  win is one of those cards).
- **From then on**  -  just talk to your chief of staff. Setup deepens
  one 60-second question at a time, while real work happens.

## The three rules your team never breaks

1. Your `inputs/` folder is sacred  -  nothing ever changes files there.
2. Nothing irreversible (send / publish / delete / charge) without your "go."
3. Any big build gets a one-page plan you approve first.

## Anytime

- **/campus-doctor**  -  plain-English health check ("is everything OK?").
- **/campus-map**  -  bake a double-click dashboard of your whole campus.
- **/wiki-query**  -  "what do I know about X?" answered from your own wiki.
- **/promote-skills**  -  scan your work diary for repeated workflows and
  propose new skills (drafts only - you approve every one via
  **/review-candidates**).

## Updating a campus you already use

These steps are the same from any earlier version, v2 and v3 included. The upgrade never
deletes or rewrites anything you or your team wrote.

1. Check that a backup includes your campus folder.
2. Replace the installed plugin with the new one. Use the same edition your campus was set up
   with.
3. Open the campus folder you already use and say **update my campus**.
4. Read the list of changes it shows, then say **go**. It asks which AI apps you use with this
   folder; name the main one.
5. Say **/campus-doctor** to check the result.

Changed your mind? Say **undo the last update**, before you swap or remove the plugin. The
system files go back to how they were, anything the update added is moved into a folder under
`dean/archive/`, and nothing is deleted. Your own notes, tasks and work diary are never touched. Scheduled jobs and connected accounts belong to the app you set them up in; set them
up again if you moved to a different app.

Add-on teams you already own keep working; "legacy" entries in the team
directory adopt the new registration block whenever they next update.

**Moving to another edition.** Install that edition, open your campus folder and say
**switch my campus to the coach edition** (use the edition's name). It shows every
department name before and after and waits for you to type SWITCH. No folder or wiki page is
moved, and **undo the last update** reverses it. An ordinary update never changes your edition.

## Help

Questions, setup help and updates: the TrainingSites community,
https://trainingsites.io/members/. A security problem: follow `SECURITY.md`.
