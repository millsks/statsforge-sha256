# Package sources

For administrators. A package source is a conda channel or Python index that people can use in their [projects](projects.md). Sessions reach sources through the **package gateway**, which signs in for them.

## Add a source

In `statsforge.toml`:

```toml
[package_gateway]
url = "http://statsforge:8083"

[package_sources.conda-internal]
kind = "conda"
url = "https://packages.example.com/conda/internal"
sign_in = "shared"
username = "svc-statsforge"
```

| Setting | Meaning |
| --- | --- |
| `kind` | `conda` or `pypi` |
| `url` | The channel's address. For a Python index, include the ending, such as `/simple`. |
| `sign_in` | `none`, `shared` or `personal`. The default is `none`. |
| `username` | For `shared` only. Leave it out to send the secret as a bearer token. |
| `teams` | Organizations or teams that may use the source. Leave it out to allow everyone. |
| `files` | For Python indexes that keep files at another address, the start of that address |

Restart the application after changing the settings.

## Choose who can use it

| You want | Use |
| --- | --- |
| Everyone, with one service account | `sign_in = "shared"` |
| Some teams, with one service account | `sign_in = "shared"` and `teams` |
| Some people, decided by your repository | `sign_in = "personal"` |

Use a read-only account. With `teams`, access follows the same IdP claims as team data and is checked on every request.

With `personal`, each person saves their own token once, and the gateway passes it only to that source. It is kept in a file in their home folder that only they can read.

## Set the usual sources

New projects start with these. They must be open to every team and can't need a personal token.

```toml
[projects]
channels = ["conda-internal"]
pypi_index = "python-internal"
```

## Store the shared passwords

The gateway reads one file per `shared` source, named after the source and holding only its password or token. No session can read them. Other secrets are covered in [Secrets](secrets.md).

| Where | Put the files in |
| --- | --- |
| Local development | `.dev/secrets/sources/`, such as `.dev/secrets/sources/conda-internal` |
| Kubernetes | A Secret named `statsforge-sources`, with one key per source |
| Bare metal (planned) | A folder that only the gateway's account can read, set with `STATSFORGE_SOURCE_SECRETS` |

```
kubectl create secret generic statsforge-sources --from-file=conda-internal=./password.txt
```

For local development, use your own read-only token. Every local session runs as you, so code in a session could read the file.

## Change a password

The gateway reads the file on every request, so a new password works without a restart. Kubernetes can take a minute or two to update a mounted Secret. Changing it during a deployment works too.

Keep the old password valid until the new one is in place, or alternate between two accounts. Otherwise installs fail in between. Installed packages and running notebooks aren't affected.

## Artifactory

| Repository type | Address |
| --- | --- |
| Conda | `https://<server>/artifactory/api/conda/<repository>` |
| PyPI | `https://<server>/artifactory/api/pypi/<repository>/simple` |

- **Use a virtual repository** when you can. One address then covers your internal packages and the public ones that Artifactory caches.
- **Sign in** with an identity token. Set `username` to the account it belongs to, or leave `username` out to send the token by itself. In Artifactory, give the account read access to only the repositories it needs.
- **Limit a repository to some people** with Artifactory's own permissions and `sign_in = "personal"`.
- **Cloud storage:** the gateway asks Artifactory to send files itself instead of redirecting to S3 or a similar service, so you need a firewall rule only for Artifactory. If your server redirects anyway, the gateway follows, without passing on the password.
- **Blocked packages:** if a policy blocks a download, Pixi shows error 403. The gateway's log names the file.

To try your own server from your computer, add the source to `statsforge.toml`, put your token in `.dev/secrets/sources/<source name>`, and restart `pixi run dev`. Then make a project with `sources=["<source name>"]`. Don't commit your server's address if it's private.

## Good to know

- **Lock files keep the gateway's address.** If `[package_gateway] url` or a source's name changes, existing projects need `pixi.toml` and `pixi.lock` updated.
- **Passwords never appear** in a session, project file, lock file or log. Each package download is logged with the user, team and source.
- **Company certificates:** set `SSL_CERT_FILE` for the gateway if your repository uses a private certificate authority. `HTTPS_PROXY` works too.
- **People can still edit a project to use another address.** Network rules have to block that, and [issue 34](https://github.com/millsks/statsforge/issues/34) tracks them. With the gateway, sessions don't need any outside access for packages.
- **Tested with** conda-forge, PyPI and made-up servers that need a password, including one that copies Artifactory's layout. It hasn't been tried with a real Artifactory server yet.
