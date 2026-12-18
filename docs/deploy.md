# Deploying and going back

## Who can deploy

Anyone whose Azure account holds **Website Contributor** on the Function App
`chd-ds-token-issuer` (subscription OCHA-PROD). Since 17 December 2026 that is the data
science team's ADM accounts. The script needs `az`, `uv`, `zip`, `unzip`, `git` and
`python3`.

Deploys from GitHub Actions are planned and wait on a deploy identity from OCHA IT
([ADR-0003](decisions/0003-one-deploy-script-with-a-way-back.md)).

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

## What not to do

- **Do not use `az functionapp deployment source config-zip`.** On 25 September 2026,
  with az 2.77.0, it stored an 80-byte file path in place of the package. Every page
  using the service lost its data for about an hour.
- **Do not overwrite a package in storage by hand.** The app may be running it.
- **Do not edit `WEBSITE_RUN_FROM_PACKAGE` in the portal.** Use the scripts, which check
  the result.
