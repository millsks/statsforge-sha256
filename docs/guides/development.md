# Development

| Your computer | Whole app | Everything except the hub |
| --- | --- | --- |
| Linux | Yes | Yes |
| macOS on Apple silicon | Yes | Yes |
| Windows with WSL 2 | Yes, inside WSL | Yes, inside WSL |
| Windows without WSL | No | Yes |

"The hub" is the Statsforge package in `packages/hub`. It is built on [JupyterHub](https://jupyterhub.readthedocs.io), which doesn't support Windows, so anything that starts the hub needs Linux or macOS. WSL 2 gives Windows developers a real Linux system, which also matches production most closely.

## Commands

| Command | What it does |
| --- | --- |
| `pixi run setup` | Installs the data science pack and PostgreSQL 17, then makes example data. Add `--all-packs` for the other packs. |
| `pixi run dev` | Starts PostgreSQL, a test IdP, the hub with its proxy, and the data and package gateways |
| `pixi run dev --reload` | Also restarts the hub or a gateway when its Python code changes. Running sessions keep going. |
| `pixi run stop` | Stops everything, including parts left behind by a crash |
| `pixi run reset` | Stops everything and deletes `.dev`, after asking |

All local data is in the `.dev` folder: the database, notebooks, team folders, generated passwords and the made-up users in `users.json`. Nothing is installed outside the repository, apart from Pixi's package cache.

Restart `dev` after you change `statsforge.toml`. New teams get their database schema then.

Everything listens on 127.0.0.1 only. [Processes and ports](processes-and-ports.md) lists each part. PostgreSQL is on port 5433. To look inside it:

```
PGPASSWORD=$(cat .dev/run/password_postgres) .pixi/envs/postgres17/bin/psql -h 127.0.0.1 -p 5433 -U postgres statsforge
```

To use another PostgreSQL server instead, set the addresses in the [database guide](database.md) before `pixi run dev`.

To try a private channel, see [Package sources](package-sources.md). The default setup needs no passwords.

## If something goes wrong

| Message | What to do |
| --- | --- |
| This copy isn't set up yet | Run `pixi run setup` |
| Already running, or part of it was left behind | Run `pixi run stop` |
| A port is used by another program | Stop that program, or change the port in `statsforge.toml` |
| This pack isn't installed | Run the command in the message |
| PostgreSQL won't run as root | Use a normal user account |

If local data is in a bad state, `pixi run reset` starts over.

## Windows with WSL 2

Nobody has tested these steps yet; [issue 28](https://github.com/millsks/statsforge/issues/28) tracks that.

1. In PowerShell, run `wsl --install`, then restart if asked. Some companies need to allow this first.
2. Open the Linux terminal and [install Pixi](https://pixi.sh).
3. Clone the repository inside Linux, such as in `~/statsforge`. Files under `/mnt/c` are much slower.
4. Follow the steps in the [main README](../../README.md#run-it).

Open http://127.0.0.1:8000 in your Windows browser as usual. In VS Code, the WSL extension lets you edit and debug the Linux copy from Windows.

## Windows without WSL

The `windows` environment has everything except the hub. Use it for the data gateway, libraries, SAS files, claims and launch rules, the foundry and documentation.

```
pixi install -e windows
pixi install -e postgres17
pixi run -e windows examples
pixi run -e windows test
pixi run -e windows lint
```

Tests that need the hub or the spawners are skipped, and CI runs them on your pull request. `statsforge dev` stops with a message, because it starts the hub.

## Before you open a pull request

- `test` and `lint` pass. `fmt` fixes most style problems.
- New behavior has a test. Changes to launch rules or the data gateway also need a test that tries to break them.
- The docs change along with the behavior they describe.

CI runs everything on Linux and macOS, the full set again on Python 3.15, the non-hub parts on Windows, and the UBI 9 images.
