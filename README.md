# ds-token-issuer

A small shared service that gives web pages a short-lived, read-only pass to one folder
of the team's Azure storage, so a browser can read map and data files directly from
storage. No password or storage key is stored anywhere.

- **Address:** `https://chd-ds-token-issuer.azurewebsites.net/api/token`
- **Runs as:** the Azure Function App `chd-ds-token-issuer` (details in
  [docs/infrastructure.md](docs/infrastructure.md))
- **Used by:** every page listed in the allow-list, [`allowlist.json`](allowlist.json)

The code lived in `OCHA-DAP/ds-geospatial-impact-estimates` (folder `token-issuer/`)
until December 2026. Its history moved here with it. Why it moved:
[ADR-0002](docs/decisions/0002-own-repository-with-review-as-the-gate.md).

## How it works

```mermaid
sequenceDiagram
    participant B as Browser (a public page)
    participant I as Token issuer (this service)
    participant A as Azure sign-in
    participant S as Storage (imb0chd0dev)
    B->>I: GET /api/token?app=flood-labels&tier=platinum
    I->>I: Is this app and tier on the allow-list? If not: 400
    I->>A: As my own identity, give me a signing key (valid 24 h)
    I->>B: A pass for that one folder: read and list only, 24 h
    B->>S: Read files in that folder, pass attached
    S->>B: File contents
```

The pass is an Azure *SAS token*. The service signs it with a key that Azure issues to
the service's own identity for 24 hours (a *user delegation key*), which is why no
storage key has to be kept in any setting. Background and the options that were
rejected: [ADR-0001](docs/decisions/0001-keyless-sas-token-issuer.md).

## Calling it

```
GET /api/token?app=<app>&tier=<tier>
```

`app` and `tier` choose one entry of the allow-list. With no parameters the service
answers for `app=satellite-viewer`, `tier=prod`.

```jsonc
{
  "account": "imb0chd0dev",
  "container": "projects",
  "base_url": "https://imb0chd0dev.blob.core.windows.net/projects/ds-geospatial-impact-estimates",
  "platinum_dir": "platinum-prod",      // the folder the pass covers, under base_url
  "sas": "st=...&se=...&sp=rl&sr=d&...", // the pass: append it to a file address
  "mode": "delegation-platinum",
  "expires": "2026-07-14T18:07:03Z"
}
```

An app or tier that is not on the allow-list gets **400**. If Azure cannot issue the
signing key, the answer is **503** with `"error": "mint_failed"`.

To see what is running:

```
GET /api/version
```

```jsonc
{
  "version": "a04e7981c2d3",   // the commit of this repository the service was built from
  "apps": { "satellite-viewer": ["staging", "prod"], "flood-labels": ["platinum"] }
}
```

In a page:

```js
const t = await fetch(
  "https://chd-ds-token-issuer.azurewebsites.net/api/token?app=flood-labels&tier=platinum"
).then((r) => r.json());
const url = `${t.base_url}/${t.platinum_dir}/catalog.json?${t.sas}`;
```

Fetch once when the page loads, keep the answer in memory, and fetch again before
`expires`. The field names are a fixed contract: live pages read `base_url`,
`platinum_dir` and `sas`, and tests in this repository stop them from changing.

## Who can get a pass, and why that is safe

The address is open: anyone can ask, with no sign-in. What protects the data is that a
pass exists only for folders on the allow-list, and each pass is read-only, limited to
that folder, and expires after 24 hours.

So the allow-list is the control. **An entry makes its folder public.** The service's
identity can read the whole `imb0chd0dev` storage account, so one careless entry could
publish any folder in it. That is why every change to this repository needs an approval
from a code owner before it can merge, and why only merged code is deployed.

Only public data may be registered. Data that must stay private does not belong behind
this service at all.

## Adding an app

Open a pull request that adds an entry to the allow-list. The steps, the questions a
reviewer asks, and what to do when the data is in another storage account are in
[docs/adding-an-app.md](docs/adding-an-app.md).

## Deploying

Merged code reaches the live service with one script, which checks every registered app
afterwards and puts the previous version back by itself if a check fails:

```bash
scripts/deploy.sh
```

Who can run it, what it does step by step, and how to go back to an older version:
[docs/deploy.md](docs/deploy.md).

## Working on the code

```bash
uv run pytest                              # contract, token limits, allow-list rules
uv run ruff check .                        # lint
uv run python scripts/verify.py            # check the live service (no sign-in needed)
scripts/host_check.sh "$(scripts/build.sh)"  # start the package in the Functions runtime (Docker)
```

| Path | What it is |
|---|---|
| `allowlist.json` | The allow-list: which apps get a pass, and for which folder |
| `allowlist.py` | Loads the allow-list and refuses one that breaks a rule |
| `function_app.py` | The service: the one HTTP function |
| `host.json` | Azure Functions host settings |
| `pyproject.toml`, `uv.lock` | Libraries and their exact versions |
| `scripts/` | Build, deploy, go back, and check |
| `tests/` | What the checks on every pull request assert |
| `docs/decisions/` | Decision records: why things are the way they are |
