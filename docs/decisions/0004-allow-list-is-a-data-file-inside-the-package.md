---
status: "proposed"
date: 2026-12-17
deciders: Zack Arno, Tristan Downing
---

# The allow-list is a data file that ships inside the package

## Context and Problem Statement

The allow-list was a Python dict in the middle of `function_app.py`. Adding an app meant
editing the service's code, and what each entry was for lived in comments that nothing
required. The rules an entry must meet (a real folder, a storage account the identity
can read) were in a test file only, so they held at review time but not when the
service started.

A second question came up while deploys were blocked in late 2026: should the list be
changeable without a deploy, by keeping it in storage where the running service reads it?

## Decision Drivers

* An entry makes a folder public, so the list that is live must be the list that was reviewed.
* A wrong list must be noticed at once, not served.
* Adding an app should not need knowledge of the code.

## Considered Options

1. Keep the dict in `function_app.py`.
2. A data file, `allowlist.json`, checked by a loader, shipped inside the package.
3. A data file in storage that the running service re-reads.

## Decision Outcome

Option 2. `allowlist.json` holds the entries; each one must say which page uses it
(`page`) and what the folder holds (`holds`). `allowlist.py` loads it when the service
starts and refuses the whole list if any entry breaks a rule, if an app appears twice,
or if the file is missing or unreadable. A service that cannot load its list does not
start; the checks after a deploy then fail and the deploy script puts the previous
package back.

The file travels in the same zip as the code. Code and list are reviewed together,
deployed together and rolled back together.

### Consequences

* Good, because adding an app is a few lines of JSON with a required explanation.
* Good, because the same rules hold in the tests and in the running service.
* Good, because the list can be read by other tools (a catalogue page, the knowledge base).
* Bad, because JSON has no comments; anything worth saying goes in `page` or `holds`.
* Bad, because a new app still needs a deploy. Once merges deploy automatically
  (ADR-0003) that is no extra step.

## Pros and Cons of the Options

### Keep the dict in the code

* Good, because there is nothing to load and nothing to fail.
* Bad, because every new app is a change to the service's source, and descriptions and
  rules stay optional.

### A file in storage, re-read by the running service

* Good, because a new app would be live without a deploy.
* Bad, because it opens a second way to change who gets a pass. Anyone who can write to
  that storage location could publish a folder with no pull request and no approval,
  which removes the gate ADR-0002 sets up.
* Bad, because code and list become two things with separate histories: a rollback of
  one does not roll back the other.
* Bad, because an open, anonymous service would depend on one more read that can fail,
  and would have to choose between failing or serving a stale list when it does.
