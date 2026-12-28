# Bare metal

Not built yet; [issue 20](https://github.com/millsks/statsforge/issues/20) tracks it. The plan is SystemdSpawner, one Linux user per person and systemd units for the hub and proxy, all from the same `pixi.lock`. Don't use the local development spawner on a shared server: it runs every session as the same user.
