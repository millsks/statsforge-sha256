# Packs decide what is installed, so JupyterLab doesn't add extensions or contact outside sites for updates and news.
SESSION_ARGUMENTS = (
    "--LabApp.extension_manager=readonly",
    "--LabApp.check_for_updates_class=jupyterlab.handlers.announcements.NeverCheckForUpdate",
    "--LabApp.news_url=None",
)
