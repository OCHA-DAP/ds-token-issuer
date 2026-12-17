# Adding an app

An "app" here is a web page that needs to read files from one storage folder. Adding it
means adding one entry to the allow-list. After the pull request merges and the service
is deployed, the page can ask for a pass.

## Before you start: is the folder public?

A pass can be requested by anyone on the internet. Registering a folder publishes
everything in it, including files a pipeline writes there later. Register the folder
only if all of it is meant to be public, now and in future. If part of it is internal,
have the pipeline write the public part to its own folder and register that.

## Steps

1. **Check the folder exists** in storage. The checks after a deploy list every
   registered folder; a missing one fails the deploy.
2. **Add the entry** to [`allowlist.json`](../allowlist.json):

   ```json
   "my-app": {
     "page": "Which page reads this, with its address.",
     "holds": "What the folder holds and which pipeline writes it.",
     "account": "imb0chd0dev",
     "container": "projects",
     "project_prefix": "ds-my-project",
     "dirs": { "data": "processed/site-data" }
   }
   ```

   `project_prefix` is the folder inside the container; `dirs` maps each tier name to
   a folder under it. The page then calls `/api/token?app=my-app&tier=data` and reads
   `projects/ds-my-project/processed/site-data/...`.

   Register the narrowest folder the page needs. Use several tiers when the page reads
   several folders. `page` and `holds` are required: they are what a reviewer, and
   anyone reading the list later, has to go on.
3. **Run the checks**: `uv run pytest`. The list is refused if an entry has an empty or
   odd path, an unknown storage account, a missing description, an unexpected field, or
   a name that is not lower-case words joined by hyphens. The service applies the same
   rules when it starts, and does not start with a list that breaks one.
4. **Open a pull request** and fill in the allow-list checklist. A code owner reviews
   whether the folder is public and narrow enough.
5. **After merge, deploy** ([deploy.md](deploy.md)). The deploy checks your entry
   against the live service.
6. **Allow the page's address on the storage account** if the browser reports a CORS
   error. That is a setting on the storage account, not on this service.

## If the data is in another storage account

The service's identity can read one storage account, `imb0chd0dev`. For any other
account (including `imb0chd0prod`):

1. Ask OCHA IT to give the identity (listed in [infrastructure.md](infrastructure.md))
   the role **Storage Blob Data Reader** on that storage account. The team cannot assign
   roles itself.
2. Once granted, add the account to `ACCOUNTS_THE_IDENTITY_CAN_READ` in
   `allowlist.py`, in the same pull request as the entry.

Think before asking: the grant lets the service read the *whole* account, and from then
on one allow-list entry can publish any folder in it.

## Removing an app

Delete the entry, merge, deploy. Passes already issued stay valid until they expire, at
most 24 hours later.
