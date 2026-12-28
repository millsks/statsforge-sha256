# Bare metal

Not built yet; this is milestone 5. The plan is SystemdSpawner, one Linux user per person and systemd units for the hub and proxy, all from the same `pixi.lock`. Don't use the local development spawner on a shared server: it runs every session as the same user.
