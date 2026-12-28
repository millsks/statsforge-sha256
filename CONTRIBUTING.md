# Contributing to Statsforge

Bug reports, fixes, documentation and SAS knowledge are all welcome. You don't need to write Python to help: people who know SAS can test examples and point out wrong results.

**Found a security problem?** Don't open an issue. Follow the [security policy](SECURITY.md).

## Find something to do

Work is tracked in [issues](https://github.com/millsks/statsforge/issues), and each one belongs to a [milestone](https://github.com/millsks/statsforge/milestones). Each issue lists what has to be true before it is done.

- **Small fixes:** open a pull request.
- **Larger changes:** comment on the issue first, or open one, so nobody builds the same thing twice.
- **Settled decisions:** check the [decision log](docs/decisions/README.md). To change one, open an issue that says what is different now.

## Set up

You need Linux or macOS on Apple silicon, and [Pixi](https://pixi.sh) 0.87.

```
git clone https://github.com/millsks/statsforge.git
cd statsforge
pixi run setup
pixi run dev
```

If you don't have write access, clone your own fork instead. The [development guide](docs/guides/development.md) covers the other commands, common problems and Windows.

## Test

```
pixi run test
pixi run lint
```

`pixi run fmt` fixes most style problems. To run one file, use `pixi run pytest path/to/test_file.py`.

- New behavior needs a test.
- Changes to `packages/gateway` or `packages/hub/src/statsforge_hub/launch.py` also need a test that tries to break them. That code keeps teams apart.
- To add a dependency, use `pixi add`, and commit `pixi.lock` with it. Its license has to work with Apache 2.0.

## Open a pull request

1. Create a branch from `main`.
2. Keep to one topic, and update the docs in the same pull request.
3. Say what changed and why. Write `Closes #123` if it finishes an issue.
4. Wait for the checks to pass. They run on Linux, macOS and Windows, and build the container images.

A maintainer reviews and merges it. [Releasing](docs/guides/releasing.md) covers what happens after that.

## Keep private things out

This repository is public. Use only made-up people, teams, data, servers and passwords, in code, issues, screenshots and logs. Don't share a SAS program or data from an employer or customer, even with the names changed.

## License

By contributing, you agree that your work is licensed under [Apache 2.0](LICENSE), and that you have the right to share it.
