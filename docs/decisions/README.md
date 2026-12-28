# Decision log

Statuses: **decided**, **proposed** (recommended, not confirmed) and **open** (needs an answer). The reasoning is in the [architecture](../architecture/README.md).

## Decided

| Area | Decision |
| --- | --- |
| Name | Statsforge, with the pack builder called the foundry |
| License | Apache 2.0. It is compatible with the components and has a clear patent grant. |
| Foundation | Its own project on JupyterHub and JupyterLab, without Nebari or Helm |
| Packaging | Everything installed through Pixi, in one monorepo |
| Adding packages | Anyone can add packages in their own Pixi projects, using `pixi-kernel`, from channels and mirrors an administrator approves. Packs stay fixed. Built for local use; [issue 33](https://github.com/millsks/statsforge/issues/33) tracks the rest. |
| Private packages | A package gateway signs in with a shared read-only account. Sources can be limited to teams by IdP claims, or use each person's own token. |
| Secrets | Read from files instead of environment variables, with one folder for each process. Database addresses stay in the settings file, without passwords. The proxy's token is the exception. See [Secrets](../guides/secrets.md). |
| Python | 3.14, with a path to 3.15 |
| Footprint | One namespace for the whole application |
| Images | UBI 9, with Python and packages from the Pixi lockfile. The hub, proxy and both gateways share one image and one Deployment. |
| Access | OIDC through PingFederate or another IdP. Organization, team and role come from claims that share a common prefix. |
| Sessions | Each session belongs to exactly one team |
| Data sources | SAS files on shared drives, databases, warehouses and object storage |
| Shared drives | Access is granted per team. SAS drives are mounted read-only, and results are saved to team storage or PostgreSQL. This protects the original data, and Python can't write `.sas7bdat` files that SAS can open. |
| SAS programs | Python equivalents only. Existing SAS code is converted, not executed. |
| Database | One PostgreSQL 17 database, with an app schema and one or more schemas per team. DuckDB is an optional tool in packs. No Redis. |
| Database access | One read role and one read/write role, held by a data gateway. Claims decide what each team reaches. |

## Proposed

| Area | Proposal | Why |
| --- | --- | --- |
| Pack images | A separate image for each pack | Keeps the application image small, and packs change on their own |
| Windows developers | WSL 2 for the whole app, and a native environment for everything except the hub | JupyterHub doesn't run on Windows, and WSL matches production |

## Open

- Are the SAS drives on storage that can be exported over NFS?
- How will file permissions map to OpenShift's arbitrary user IDs?
