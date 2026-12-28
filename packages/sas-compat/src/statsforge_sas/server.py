"""Runs when JupyterLab starts, so Pixi can sign in to the package gateway from notebooks and terminals."""

from .sources import write_credentials


def _jupyter_server_extension_points():
    return [{"module": "statsforge_sas.server"}]


def _load_jupyter_server_extension(server):
    try:
        write_credentials()
    except OSError as error:
        server.log.warning("Projects can't use the package gateway: %s", error)
