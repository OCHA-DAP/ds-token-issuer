# Deploying and going back

## Who can deploy

Anyone whose Azure account holds **Website Contributor** on the Function App
`chd-ds-token-issuer` (subscription OCHA-PROD). Since 17 December 2026 that is the data
science team's ADM accounts. The script needs `az`, `uv`, `zip`, `unzip` and `git`.

A merge to `main` also deploys by itself from GitHub Actions; see
[Deploys from GitHub](#deploys-from-github) below.

## Deploy

```bash
az login                                             # your ADM account
az account set --subscription 3767353a-61dc-440a-b098-a362318edbe0
git switch main && git pull
scripts/deploy.sh
```

What the script does:

| Step | What happens | Where things are |
|---|---|---|
| 1 | Refuses to run unless the checkout is clean and its commit is on `origin/main` | so only reviewed code is deployed |
| 2 | Builds the package: code plus Linux builds of the libraries in `uv.lock` | `dist/token-issuer-<commit>.zip` |
| 3 | Saves the address of the package the app runs now | a private file in `~/.local/state/ds-token-issuer/` |
| 4 | Uploads the new package beside the old ones | storage account `chd0tokenissuer`, container `deploy`, `token-issuer-<commit>.zip` |
| 5 | Points the app at the new package (app setting `WEBSITE_RUN_FROM_PACKAGE`), checks the setting, restarts | the Function App |
| 6 | Waits until the live service reports this commit at `/api/version`, then asks for a pass for every registered app and uses each pass against storage | `scripts/verify.py` |
| 7 | If anything in 5 or 6 fails, points the app back at the saved package, restarts and checks again | exits with an error |

The app is restarted once, so for a short time (normally under a minute) a page that asks
for a pass may wait or get an error and has to retry.

The checks in step 6. First, once:

- `/api/version` reports the commit that was just deployed, and the same apps and tiers
  as the allow-list in the checkout.

Then, for every app and tier:

- the service answers 200 with exactly the documented fields;
- the pass is read-and-list only, for a folder;
- the pass can list its own folder;
- the pass is refused (403) on the parent folder;
- an app that is not registered is refused (400).

A failure names its kind, for example `OTHER PACKAGE ANSWERING`, `NOT DEPLOYED`,
`MISSING FOLDER`, `TOKEN REFUSED` or `UNAVAILABLE`.

## Go back to an older version

Every deployed package stays in storage, named after its commit.

```bash
scripts/rollback.sh --list                             # what is in storage, newest first
scripts/rollback.sh --to token-issuer-<commit>.zip     # switch, restart, check
```

`token-issuer.zip` (no commit in the name) is the last package deployed from the old
repository, on 25 September 2026.

The checks compare the live service with the allow-list in your checkout. After going
back, the allow-list is reported as different and an app registered later than that
package as `NOT DEPLOYED`; both are expected.

## Check the live service without deploying

```bash
uv run python scripts/verify.py
```

This uses only the public address, so it needs no Azure sign-in. The same check runs
every morning in GitHub Actions (workflow *Live check*).

## Deploys from GitHub

The workflow `.github/workflows/deploy.yml` runs `scripts/deploy.sh` after the checks
pass on `main`, so a merge deploys itself. It signs in to Azure without any stored
password: GitHub issues the job a short-lived identity token, and Azure accepts that
token for one managed identity.

The workflow depends on four things. All four have been in place since 18 December 2026:

1. **The identity** (created by OCHA IT): user-assigned managed identity
   `chd-ds-token-issuer-deploy` in resource group `IMB-CHD-DataScience-EastUS2`, with
   **Website Contributor** on `chd-ds-token-issuer` only. Its own identity, not one
   shared with another app: whichever repository an identity trusts can deploy every app
   that identity has a role on.
2. **The trust** (set by the team, which holds Managed Identity Contributor on the
   identity): federated credential `github-ds-token-issuer-production` on that identity,
   with exactly

   | Field | Value |
   |---|---|
   | Issuer | `https://token.actions.githubusercontent.com` |
   | Subject | `repo:OCHA-DAP@5087346/ds-token-issuer@1501152000:environment:production` |
   | Audience | `api://AzureADTokenExchange` |

   The subject was read from a real run of this repository on 17 December 2026. Azure
   accepts a wrong subject without complaint and the sign-in then fails, so copy it
   exactly. The numbers are GitHub's IDs for the organisation and the repository; the
   name-only form (`repo:OCHA-DAP/ds-token-issuer:...`) does not match for this
   repository.
3. **Three variables** on the `production` environment of this repository (Settings,
   Environments). They are identifiers, not secrets:
   `AZURE_CLIENT_ID` (the identity's client ID), `AZURE_TENANT_ID`,
   `AZURE_SUBSCRIPTION_ID` (`3767353a-61dc-440a-b098-a362318edbe0`).
4. **The `production` environment limited to `main`**, so no other branch can ask for
   the identity token.

What to expect from it:

- **Every merge to `main` restarts the app**, a docs-only merge included: packages are
  named after the commit, so each merge is a new package.
- **Only the tip of `main` is deployed.** A run for any other commit stops with an error
  before it signs in to Azure. This is what makes re-running an old run harmless. It
  also means that when two merges land within a few minutes, the run for the first one
  ends red and the second one deploys both.
- **To go back to older code**, use `scripts/rollback.sh`, or revert the change in a
  pull request. Do not re-run an old Deploy run.

To deploy `main` again without a merge: Actions, Deploy, Run workflow.

To check the set-up, for example after a failed sign-in:

```bash
az identity federated-credential list --identity-name chd-ds-token-issuer-deploy \
  -g IMB-CHD-DataScience-EastUS2 --query "[].{name:name, subject:subject}" -o table
gh api repos/OCHA-DAP/ds-token-issuer/environments/production/variables \
  -q '.variables[] | "\(.name)=\(.value)"'
```

## What not to do

- **Do not use `az functionapp deployment source config-zip`.** On 25 September 2026,
  with az 2.77.0, it stored an 80-byte file path in place of the package. Every page
  using the service lost its data for about an hour.
- **Do not overwrite a package in storage by hand.** The app may be running it.
- **Do not edit `WEBSITE_RUN_FROM_PACKAGE` in the portal.** Use the scripts, which check
  the result.
