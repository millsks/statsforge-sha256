# Statsforge

An open-source, multi-tenant Python analytics platform for teams moving off SAS. It is built on JupyterHub and JupyterLab, and everything installs through [Pixi](https://pixi.sh).

This is an early skeleton. It isn't ready for real data.

## Run it

You need Pixi 0.87.

```
pixi install -e data-science
pixi run examples
pixi run dev
```

Open http://127.0.0.1:8000 and choose a made-up user:

| User | What you see |
| --- | --- |
| ana | Fraud Analytics only |
| ben | Credit Risk only |
| cam | Both teams, one per session |
| dee | No access |
| eli | A team that no administrator has set up |
| fay | Fraud Analytics, but can only read database tables |

In a notebook, open a SAS library by name:

```python
from statsforge_sas import lib

lib("fraud")["alerts"].head()
```

### Database libraries

Each team gets a PostgreSQL schema, named in `statsforge.toml`:

```toml
libraries.warehouse = { kind = "postgres", schema = "fraud" }
```

```python
warehouse = lib("warehouse")
warehouse["alerts"].read(columns=["id", "amount"], where=[("region", "=", "EAST")])
warehouse["results"].save(frame)  # fails if the table exists
warehouse["results"].save(frame, mode="replace")  # or "append"
```

Two database roles serve everyone, and claims in the IdP decide who reaches what:

| Role in the claim | Team data |
| --- | --- |
| `reader` | Read |
| `member`, `admin` | Read and save |

Add `access = "read"` to a library to make it read-only for everyone.

Sessions never hold a database password, because anyone who can run code in a session could read it. They ask the **data gateway** (`packages/gateway`), which checks the user's team with the hub, then uses the read role to read and the read/write role to save. Set both before `pixi run dev`:

```
export STATSFORGE_DATABASE_READ_URL="postgresql://reader:password@host:5432/statsforge?sslmode=require"
export STATSFORGE_DATABASE_WRITE_URL="postgresql://writer:password@host:5432/statsforge?sslmode=require"
```

Your database administrator needs to run this for each team schema, so tables saved through Statsforge can be read back:

```sql
GRANT USAGE ON SCHEMA fraud TO reader;
GRANT USAGE, CREATE ON SCHEMA fraud TO writer;
GRANT SELECT ON ALL TABLES IN SCHEMA fraud TO reader;
GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA fraud TO writer;
ALTER DEFAULT PRIVILEGES FOR ROLE writer IN SCHEMA fraud GRANT SELECT ON TABLES TO reader;
```

The gateway doesn't accept SQL. Both roles can reach every team's schema, so one user's query could reach another team's data. Use DuckDB for SQL instead; it runs in the session on data the team was allowed to read:

```python
import duckdb

alerts = lib("fraud")["alerts"].read()
regions = warehouse["regions"].read()
duckdb.sql("""
    SELECT manager, sum(amount) AS total
    FROM alerts JOIN regions USING (region)
    GROUP BY manager
""").df()
```

To see access being removed, edit `.dev/users.json` while a session is running, then reload the hub's home page. The recheck happens every 300 seconds; lower `recheck_access_seconds` in `statsforge.toml` to see it sooner.

## Match your IdP's names

Each user's claim lists their role in each team. By default an entry looks like `statsforge:retail-banking:fraud-analytics:reader`. Every entry starts with a common prefix, and entries without it are ignored. Change the prefix and pattern to match your IdP:

```toml
[oidc]
entitlements_claim = "entitlements"
entitlements_pattern = "APP_SF_{organization}_{team}_{role}"
```

If your names don't contain the team and role, list them instead:

```toml
[oidc.entitlement_names]
"CN=APP-FRAUD-RO,OU=Groups" = "retail-banking/fraud-analytics:reader"
"CN=APP-FRAUD-RW,OU=Groups" = "retail-banking/fraud-analytics:member"
```

Someone with both roles in a team gets the higher one. Anything that doesn't match gives no access.

## Make a pack

```
pixi run statsforge foundry new risk-modeling xgboost
pixi run statsforge foundry build risk-modeling
pixi run statsforge pack add risk-modeling --org commercial-banking
```

## One database, several schemas

Everything fits in a single PostgreSQL database. Version 17 is tested.

| Schema | Holds | Who uses it |
| --- | --- | --- |
| `statsforge` | The hub's users, sessions and sign-in state | The hub only |
| One per team | That team's tables | The gateway, for that team |
| One per line of business (optional) | Tables shared between its teams | The gateway, for teams that list it |

Development uses SQLite for the hub unless you set its address:

```
export STATSFORGE_DB_URL="postgresql+psycopg2://writer:password@host:5432/statsforge?sslmode=require"
```

Create the app schema first. Don't grant the read role anything on it:

```sql
CREATE SCHEMA statsforge;
GRANT USAGE, CREATE ON SCHEMA statsforge TO writer;
```

Change its name with `db_schema` in `statsforge.toml`. Statsforge won't start if a team library points at it. If you can have a third role, give it to the hub, so the gateway's roles can't reach the app schema at all. A connection pooler in front of the database must allow the `options` setting, which is how the hub selects its schema.

To share tables across a line of business, list the same schema for each team and leave out `access = "read"` only for the team that maintains it:

```toml
libraries.shared = { kind = "postgres", schema = "retail_shared", access = "read" }
```

## Layout

| Folder | Contents |
| --- | --- |
| `packages/hub` | Claims, settings, launch rules and JupyterHub configuration |
| `packages/gateway` | The data gateway, the only part that can sign in to the team database |
| `packages/spawners` | How a session starts, locally and on Kubernetes |
| `packages/sas-compat` | Named libraries and SAS file reading |
| `packages/cli` | The `statsforge` command and the test IdP |
| `packages/labext` | JupyterLab extensions (empty) |
| `packs` | One manifest per software pack |
| `deploy` | Kubernetes manifests, the image build and bare-metal notes |

`packages/hub/src/statsforge_hub/launch.py` and everything in `packages/gateway` keep teams apart. Review changes to them with extra care.

## Test it

```
pixi run test
pixi run lint
pixi install -e postgres17   # adds the PostgreSQL tests
pixi run -e py315 test
```

The end-to-end tests start a real hub and try to cross team boundaries.

## Known limits

- **Local sessions aren't isolated.** They all run as you. The settings file has to opt in, and it must never be used on a shared server.
- **Kubernetes is untested on a cluster.** The manifests build and pod settings have unit tests, but nothing has been deployed and the images haven't been built. Each pack needs an `image` in its `pack.toml` first.
- **Team volumes are created by hand** on Kubernetes, named `team-<organization>--<team>`.
- **A session that touches nothing isn't rechecked.** Access is rechecked before each launch, on hub visits and when a session uses database libraries. A session that does none of these can keep its team folder after a role change.
- **Session limits can be passed by one or two** if several launches start at the same moment.
- **SAS and Parquet libraries are read-only.** Object storage isn't built yet.
- **The gateway reads whole columns and rows, not totals.** Grouping happens in the session for now.
- **The admin role** has no extra powers beyond `member` yet.

## License

Statsforge is licensed under [Apache 2.0](LICENSE). SAS is a registered trademark of SAS Institute Inc. This project isn't affiliated with or endorsed by SAS Institute.

Packages installed by Pixi keep their own licenses. Most are BSD, MIT or Apache. The PostgreSQL drivers (psycopg) are LGPL, and are used as separate, unmodified libraries. If you share container images, include the license texts of the packages inside them.
