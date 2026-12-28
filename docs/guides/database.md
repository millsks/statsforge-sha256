# Database

Everything fits in a single PostgreSQL database. Version 17 is tested.

| Schema | Holds | Who uses it |
| --- | --- | --- |
| `statsforge` | The hub's users, sessions and sign-in state | The hub only |
| One per team | That team's tables | The gateway, for that team |
| One per line of business (optional) | Tables shared between its teams | The gateway, for teams that list it |

`pixi run dev` runs its own PostgreSQL with all of this in place, so you need this guide only for a real server, or to use your own while developing. Give the hub its address:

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

## Team libraries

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

Sessions never hold a database password, because anyone who can run code in a session could read it. They ask the **data gateway** (`packages/gateway`), which checks the user's team with the hub, then uses the read role to read and the read/write role to save. Give the gateway both addresses:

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

With these grants, `mode="replace"` works only on tables that Statsforge created, because PostgreSQL lets only an owner drop a table.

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
