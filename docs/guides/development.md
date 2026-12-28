# Development

| Your computer | Whole app | Everything except the hub |
| --- | --- | --- |
| Linux | Yes | Yes |
| macOS on Apple silicon | Yes | Yes |
| Windows with WSL 2 | Yes, inside WSL | Yes, inside WSL |
| Windows without WSL | No | Yes |

"The hub" is the Statsforge package in `packages/hub`. It is built on [JupyterHub](https://jupyterhub.readthedocs.io), which doesn't support Windows, so anything that starts the hub needs Linux or macOS. WSL 2 gives Windows developers a real Linux system, which also matches production most closely.

## Windows with WSL 2

This is the best choice for most Windows developers.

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
