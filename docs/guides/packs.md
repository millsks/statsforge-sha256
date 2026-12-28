# Packs

A pack is a Pixi environment that people can choose when they start a session, plus a manifest in `packs/<name>/pack.toml`. The foundry creates and builds packs. The `pack` commands manage finished ones.

People can also add packages for themselves in a [project](projects.md). Make a pack when many people need the same packages.

## Make a pack

```
pixi run statsforge foundry new risk-modeling xgboost
pixi run statsforge foundry build risk-modeling
pixi run statsforge pack add risk-modeling --org commercial-banking
```

`foundry new` adds the environment to `pixi.toml`. `foundry build` locks and installs it, then checks that a session can start in it. `pack add` turns it on, and `--org` allows it for one organization. Restart the hub to apply the change.

## See what is available

```
pixi run statsforge pack list
```

On Kubernetes, each pack also needs an `image` in its manifest. Build one with [`deploy/images/Containerfile`](../../deploy/images/Containerfile).
