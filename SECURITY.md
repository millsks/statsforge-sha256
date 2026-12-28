# Security policy

## Report a problem privately

Don't open a public issue, pull request or discussion about a security problem.

1. Go to [Report a vulnerability](https://github.com/millsks/statsforge/security/advisories/new). You need a GitHub account.
2. Say what someone could do, how to repeat it, and which commit you used.
3. Leave out real data, passwords and tokens.

Only you and the maintainers can see the report. If that page isn't available, open an issue that says only that you need a private contact. Don't include any details.

Statsforge has a small team, so there is no guaranteed reply time. We'll tell you when we've confirmed the problem and when it's fixed, and credit you if you want. Please give us time to fix it before you share it.

## Supported versions

There are no releases yet. Fixes go to the `main` branch only.

**Statsforge isn't ready for real data.** It hasn't been tested on a cluster, and nobody outside the project has reviewed its security.

## What to report

We most want to hear about ways to:

- reach another team's data, files or session
- keep or gain access that a person's claims don't allow
- save data with read-only access
- read a password, token or signing key that a session shouldn't have
- run SQL that the data gateway should refuse

## Already known

These don't need a report:

- **Local sessions aren't isolated.** `pixi run dev` runs every session as you, with made-up users and no passwords. Never use it on a shared computer or server.
- The gaps under [Known limits](README.md#known-limits) in the README.

For a problem in JupyterHub, JupyterLab, PostgreSQL or another package, report it to that project. Tell us too if Statsforge makes it worse.
