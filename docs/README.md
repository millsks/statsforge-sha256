# Statsforge documentation

| Folder | What belongs there | Start with |
| --- | --- | --- |
| [`architecture/`](architecture/README.md) | How Statsforge is designed and why | [Architecture](architecture/README.md) |
| [`decisions/`](decisions/README.md) | What has been decided, what is proposed and what is still open | [Decision log](decisions/README.md) |
| [`guides/`](guides/) | How to do one task | [Development](guides/development.md), [Processes and ports](guides/processes-and-ports.md), [Entitlements](guides/entitlements.md), [Database](guides/database.md), [Secrets](guides/secrets.md), [Packs](guides/packs.md), [Releasing](guides/releasing.md), [Projects](guides/projects.md), [Package sources](guides/package-sources.md), [Scan SAS programs](guides/scan-sas-programs.md), [Read SAS files](guides/read-sas-files.md), [Compare results with SAS](guides/compare-with-sas.md) |
| [`demos/`](demos/README.md) | Short recordings of what people can do | [Demos](demos/README.md) |
| [`infographics/`](infographics/README.md) | Visual pages for people new to Statsforge | [Meet Statsforge](infographics/README.md) |

To run Statsforge on your own machine, see the [main README](../README.md).

## Adding to the docs

- Write in Markdown, so pages can be read on GitHub. Only infographics are HTML. Draw diagrams with Mermaid.
- Put a page in the folder that matches its purpose, and add it to the table above.
- Update the docs in the same pull request as the change they describe.
- When a decision is made or reversed, update the decision log and the architecture together.
- Leave out real addresses, credentials and internal names. Use made-up teams, as the examples do.
