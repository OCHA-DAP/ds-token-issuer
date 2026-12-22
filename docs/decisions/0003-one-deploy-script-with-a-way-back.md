---
status: "proposed"
date: 2026-12-17
deciders: Zack Arno, Tristan Downing
---

# One deploy script for laptops and CI, with commit-named packages and a way back

> **Proposed, not yet agreed.** The scripts described here are on `main` and are how the
> repository deploys today, but nobody other than their author has reviewed the choice.
> In particular it replaces an earlier plan to use Microsoft's `Azure/functions-action`
> for deploys from GitHub (option 2 below). Change the status when the deciders agree.

## Context and Problem Statement

This Function App's plan (Linux Consumption) runs code from a zip in storage and installs
nothing at deploy time. Three deploy scripts were written for it in five months, each to
get around a missing permission, and each broke:

* `deploy.sh` needed a storage permission the team held for one week.
* `az functionapp deployment source config-zip` worked in July; on 25 September 2026
  (az 2.77.0) it stored a file path in place of the package, and every page using the
  service lost its data for about an hour.
* `deploy-zip.sh` worked until a role change on 15 October removed the team's access.

All three overwrote the single package the app was running, installed whatever library
versions were newest that day, and "verified" by printing output for a person to read.
A bad deploy was found by users.

## Decision Drivers

* A failed deploy must not stay live.
* The same commit must build the same package.
* One route, used often, not one for people and another for automation.
* No stored password.

## Considered Options

1. One script, `scripts/deploy.sh`, run by a person now and by GitHub Actions later.
2. Microsoft's `Azure/functions-action` in GitHub Actions, and a separate script for laptops.
3. GitHub Actions with the app's publish profile.

## Decision Outcome

Option 1.

* **Packages are named after their commit** (`deploy/token-issuer-<commit>.zip`) and
  never overwritten. The previous package stays in storage, so going back is a change of
  one setting (`scripts/rollback.sh`), with no build.
* **Library versions are locked** in `uv.lock` and each download is checked against its
  recorded hash.
* **The script checks its own result**: after the switch it reads the setting back, then
  asks the live service for a pass for every registered app and uses each pass against
  storage. If anything fails it points the app back at the previous package and exits
  with an error.
* **Only merged code is deployed**: the script refuses a commit that is not on
  `origin/main`.
* **CI runs the same script.** When OCHA IT provides the deploy identity, a workflow
  signs in as that identity (GitHub's OpenID Connect, no stored password) and runs
  `scripts/deploy.sh` on each merge to `main`. Until then a team member runs it.

### Consequences

* Good, because the route used by CI is the one people have already run by hand.
* Good, because a bad deploy undoes itself within minutes and says why.
* Bad, because the script reads the storage connection string from the app's settings;
  whoever can deploy can also read that secret. Running from a package with the app's
  identity instead would remove it, and needs a role grant from IT.
* Bad, because the checks could not at first tell which package answered them, so a
  deploy that changed no allow-list entry could pass on the old code for a moment after
  the restart. Closed since: every package carries its commit, the service reports it at
  `/api/version`, and the deploy waits for it.
* Bad, because old packages accumulate in storage (about 8 MB each) until someone
  removes them.

## Pros and Cons of the Options

### Azure/functions-action plus a laptop script

* Good, because it is Microsoft's supported action.
* Bad, because it is a second route that has never been run against this app, while the
  laptop route stays as the fallback nobody exercises. On this plan it does the same
  thing as the script (a zip in storage and a setting), without the checks or the way
  back.

### Publish profile

* Good, because it is how the team's App Service apps deploy, and needs nothing new from IT.
* Bad, because it needs basic-auth publishing switched on and a non-expiring password
  stored in GitHub. For a service whose code can read a whole storage account, a leaked
  deploy password is the worst secret to have.
