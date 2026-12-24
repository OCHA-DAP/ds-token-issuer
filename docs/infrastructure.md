# Infrastructure

What exists in Azure for this service, as read on 17 December 2026. The team cannot
create or change most of this itself; the last section says what needs OCHA IT.

## Resources

| Thing | Value |
|---|---|
| Subscription | OCHA-PROD, `3767353a-61dc-440a-b098-a362318edbe0` |
| Resource group | `IMB-CHD-DataScience-EastUS2` |
| Function App | `chd-ds-token-issuer` (Linux, Python 3.11, Functions v4) |
| Hosting plan | Linux Consumption ("Dynamic"). Runs only when called. |
| Public address | `https://chd-ds-token-issuer.azurewebsites.net/api/token` |
| The app's identity | system-assigned managed identity, principal `ab58f738-0a28-4b2c-a69f-96800e6630d8` |
| What the identity can read | role **Storage Blob Data Reader** on storage account `imb0chd0dev`, the whole account. Nothing else. |
| The app's own storage | storage account `chd0tokenissuer`. Holds the deployed packages in container `deploy`. No project data. |

[Open the Function App in the Azure portal](https://portal.azure.com/#@unitednations.onmicrosoft.com/resource/subscriptions/3767353a-61dc-440a-b098-a362318edbe0/resourceGroups/IMB-CHD-DataScience-EastUS2/providers/Microsoft.Web/sites/chd-ds-token-issuer)

## App settings that matter

| Setting | Value | Why |
|---|---|---|
| `WEBSITE_RUN_FROM_PACKAGE` | address of a zip in `chd0tokenissuer/deploy/`, with a read-only storage token | The app runs the code in this zip. `scripts/deploy.sh` and `scripts/rollback.sh` are the only things that should change it. |
| `AzureWebJobsStorage` | connection string of `chd0tokenissuer` | Required by Functions. The deploy script reads it to upload packages. It is a secret. |
| `FUNCTIONS_WORKER_RUNTIME` | `python` | |
| `FUNCTIONS_EXTENSION_VERSION` | `~4` | |
| `AzureWebJobsFeatureFlags` | `EnableWorkerIndexing` | Lets the runtime find the function declared in `function_app.py`. |
| `SCM_DO_BUILD_DURING_DEPLOYMENT`, `ENABLE_ORYX_BUILD` | `false` | Nothing is built on Azure; the package already contains its libraries. |

Other settings as found: cross-origin requests allowed from any address (`*`),
HTTPS-only off, basic-auth publishing off.

## Who can do what

| Action | Who |
|---|---|
| Deploy, restart, read and change app settings | Accounts with **Website Contributor** on the Function App: the data science team's ADM accounts, since 17 December 2026 |
| Merge to `main` | Needs a code owner's approval ([CODEOWNERS](../.github/CODEOWNERS)) |
| Give the identity access to another storage account | OCHA IT only |
| Deploy from GitHub Actions | Identity `chd-ds-token-issuer-deploy` (Website Contributor on this app only), which accepts only jobs of this repository's `production` environment. See [deploy.md](deploy.md#deploys-from-github) |
| Change which repository that identity trusts | Accounts with **Managed Identity Contributor** on it: the team's ADM accounts, since 18 December 2026 |
| Create identities, apps or plans | OCHA IT only |

Between 15 October and 17 December 2026 no team account could deploy: a change of role
assignments on the resource group left this app out. If a deploy fails with
`AuthorizationFailed`, check the role assignments on the app before anything else.

## Things that will need OCHA IT

- **Any other storage account**: the identity needs Storage Blob Data Reader on it
  before an app there can be registered.
- **A new hosting plan before 30 September 2028**: Microsoft retires the Linux
  Consumption plan on that date. The replacement, Flex Consumption, cannot be switched
  to in place; it is a new Function App, which IT creates. The public address would
  change unless the new app takes over this one's name.
