# Processes and ports

What Statsforge runs, what each part listens on, and who connects to it. Use it to understand your own computer, or to request firewall rules for a deployment.

- **Local** lists were checked against a running copy.
- **Kubernetes** lists come from the manifests and code. Nothing has run on a cluster yet.
- **Bare metal** isn't built yet. [What to expect](#bare-metal) is a plan.

## Ports

| Port | Name | Listens for | Local | Kubernetes | Change it with |
| --- | --- | --- | --- | --- | --- |
| 8000 | Web | Browsers | Yes | Yes, as port 80 on the Service | `[hub] bind_url` and `public_url` |
| 8001 | Proxy control | The hub | Yes | Yes, inside the pod only | `[hub] proxy_api_port` |
| 8081 | Hub | The proxy, both gateways and sessions | Yes | Yes | `[hub] internal_port` |
| 8082 | Data gateway | Sessions | Yes | Yes | `[data] port` and `url` |
| 8083 | Package gateway | Sessions | Yes | Yes | `[package_gateway] port` and `url` |
| 8888 | Session | The proxy and the hub | No, a random port | Yes, one pod per session | Fixed |
| 8090 | Test IdP | Browsers and the hub | Yes | No | The three `[oidc]` addresses |
| 5433 | Local PostgreSQL | The hub and the gateway | Yes | No | The three database addresses |

All of them use TCP and HTTP, except PostgreSQL, which uses its own protocol. Notebooks also use WebSockets on the web, hub and session ports, so anything in front of the web port must allow them.

Each notebook kernel opens six more random ports on 127.0.0.1. Only its own session uses them, and they need no firewall rule. PySpark, in the data engineering pack, opens ports of its own, starting with 4040 for its status page. Nothing outside the session can reach them on Kubernetes.

On Kubernetes, the manifests in `deploy/k8s` also hold the port numbers, so change both places.

## Processes

| Process | Started by | Needed for | If it stops |
| --- | --- | --- | --- |
| **Proxy** (`configurable-http-proxy`) | The hub locally; its own container on Kubernetes | Every request from a browser | Nobody can reach Statsforge. Running sessions keep running. |
| **Hub** (`jupyterhub`) | `pixi run dev`, or its own container | Sign-in, access checks, starting and stopping sessions | Nobody can sign in or start a session, and database libraries stop. Open notebooks work until their access needs checking again. |
| **Data gateway** (`statsforge_gateway.server`) | `pixi run dev`, or its own container | Database libraries | Database libraries stop. SAS files and notebooks still work. |
| **Package gateway** (`statsforge_gateway.packages`) | `pixi run dev`, or its own container | Installing packages in [projects](projects.md) | Nobody can add packages. Installed ones still work. |
| **Session** (`jupyterhub-singleuser`) | The hub, one per user and team | One person's JupyterLab | That session ends. Saved files are kept. |
| **Kernel** (`ipykernel_launcher`) | A session, one per open notebook | Running a notebook's code | That notebook loses its variables |
| **PostgreSQL 17** | `pixi run dev`; managed by your database team otherwise | The hub's records and team tables | The hub and database libraries stop |
| **Test IdP** | `pixi run dev`, inside the same process | Made-up users | Local sign-in stops |
| **Real IdP**, such as PingFederate | Not part of Statsforge | Sign-in and access checks | Nobody can sign in or start a session |

On Kubernetes the proxy, hub and two gateways are four containers in one pod. They talk to each other over 127.0.0.1.

## Secrets each process holds

| Process | Secrets |
| --- | --- |
| Proxy | The token the hub uses to control it |
| Hub | Its database password, the OIDC client secret, the key that encrypts sign-in state, the cookie secret, the proxy and gateway tokens and, on Kubernetes, a service account token |
| Data gateway | The passwords for the read role and the read/write role, and its own token for asking the hub |
| Package gateway | The password or token for each shared package source, in files, and the same hub token as the data gateway |
| Session | Its user's own hub token, any package tokens that person saved, plus any secrets in its team's `team-<organization>--<team>` Secret |

Everything here is read from files, except the proxy's token and the session's own. See [Secrets](secrets.md).

A session never holds a database password, a shared package password or a Kubernetes token.

## Who connects to what

```mermaid
flowchart LR
    browser[Browser] -->|8000| proxy[Proxy]
    browser -->|443| idp[IdP]
    proxy -->|8081| hub[Hub]
    proxy -->|8888| session[Session]
    hub -->|8001| proxy
    hub -->|8888| session
    hub -->|443| idp
    hub -->|443| kube[Kubernetes API]
    hub -->|5432| database[(PostgreSQL)]
    session -->|8081| hub
    session -->|8082| gateway[Data gateway]
    session -->|8083| packages[Package gateway]
    gateway -->|8081| hub
    packages -->|8081| hub
    packages -->|443| repositories[Package repositories]
    gateway -->|5432| database
```

The numbers are for Kubernetes. Locally, sessions use a random port, the test IdP uses 8090, PostgreSQL uses 5433, and there is no Kubernetes API.

## Firewall rules to request

For a Kubernetes or OpenShift deployment. Your own ports may differ from the usual ones here.

| From | To | Usual port | Encrypted |
| --- | --- | --- | --- |
| Users | The Route or Ingress | 443 | Yes, TLS ends there |
| Users | IdP | 443 | Yes |
| Hub | IdP | 443 | Yes |
| Hub and gateway | PostgreSQL | 5432 | Only if you add `sslmode=verify-full` to the addresses |
| Package gateway | Package repositories | 443 | Yes |
| Kubernetes nodes | Shared drives over NFS | 2049 | Depends on your storage |
| Kubernetes nodes | Image registry | 443 | Yes |

Inside the cluster, the hub also needs the Kubernetes API, and every pod needs DNS. Statsforge itself downloads nothing while it runs, and JupyterLab's update and news checks are turned off. Code that people run can still connect out. [Projects](projects.md) download packages through the package gateway. Computers that build it need HTTPS to conda-forge, PyPI and GitHub, or to your internal mirrors.

## What the network policies allow

[`network-policies.yaml`](../../deploy/k8s/network-policies.yaml) controls incoming traffic:

| To | Port | From |
| --- | --- | --- |
| Application | 8000 | Anywhere |
| Application | 8081, 8082, 8083 | The application and sessions |
| Sessions | 8888 | The application |

Port 8001 isn't in the list because it listens only inside the pod. Health checks come from the node and need 8000, 8081, 8082 and 8083.

Two things aren't covered yet:

- **Outgoing traffic from sessions isn't limited.** A session can connect to anything the cluster allows. [Issue 34](https://github.com/millsks/statsforge/issues/34) tracks this.
- **Traffic between pods isn't encrypted.** Requests between the application and sessions use plain HTTP, including tokens and table data. [Issue 35](https://github.com/millsks/statsforge/issues/35) tracks this.

## Bare metal

The plan is to run the proxy, hub and both gateways as system services on one server, on the ports above. Only the web port should accept connections from other computers, behind a web server that handles TLS. Each session would be a separate process with its own Linux user. [Issue 20](https://github.com/millsks/statsforge/issues/20) tracks it.

## See it on your own computer

While `pixi run dev` is running:

```
lsof -nP -iTCP -sTCP:LISTEN | grep 127.0.0.1    # macOS
ss -ltnp | grep 127.0.0.1                       # Linux
```
