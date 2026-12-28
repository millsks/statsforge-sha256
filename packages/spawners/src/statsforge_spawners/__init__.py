# Packs decide what is installed, so JupyterLab doesn't add extensions or contact outside sites for updates and news.
_ARGUMENTS = (
    "--LabApp.extension_manager=readonly",
    "--LabApp.check_for_updates_class=jupyterlab.handlers.announcements.NeverCheckForUpdate",
    "--LabApp.news_url=None",
)


def session_arguments(projects: dict | None) -> list[str]:
    """Arguments for JupyterLab. Without projects, the pack's own Python is the only kernel offered."""
    return [*_ARGUMENTS, *(() if projects else ("--KernelSpecManager.allowed_kernelspecs=python3",))]
