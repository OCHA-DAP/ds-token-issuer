## What this changes and why

<!-- One or two sentences. -->

## If this adds or changes an allow-list entry

An entry makes a storage folder readable by anyone on the internet. Reviewer and author
both confirm:

- [ ] Everything in the folder is public today, **and** everything a pipeline may write
      there later will be public too.
- [ ] The entry names the narrowest folder the page needs (not a whole project folder).
- [ ] The folder already exists in storage.
- [ ] The storage account is one the issuer's identity can already read. A new account
      needs a role grant from OCHA IT first (see `docs/adding-an-app.md`).
- [ ] A comment on the entry says which page uses it and what the folder holds.

## Checks

- [ ] `uv run pytest` passes
- [ ] Docs and decision records updated if behaviour or the deploy route changed
