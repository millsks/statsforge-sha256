"""The ``statsforge`` command."""

import argparse
import sys
from importlib import metadata
from pathlib import Path

from . import project, scan


def _local(args, root) -> int:
    if sys.platform == "win32":
        raise project.ProjectError("The hub doesn't run on Windows. See docs/guides/development.md.")
    try:
        import statsforge_hub  # noqa: F401
    except ImportError:
        raise project.ProjectError(
            f"This command needs the rest of Statsforge. In a copy of the repository, use `pixi run {args.command}`."
        ) from None
    from . import dev

    if args.command == "setup":
        dev.setup(root, args.all_packs)
    elif args.command == "dev":
        return dev.dev(root, args.reload)
    elif args.command == "stop":
        print("Stopped." if dev.stop(root) else "Nothing was running.")
    else:
        question = "Delete .dev, including local databases, notebooks and team folders? [y/N] "
        if not args.yes and input(question).strip().lower() != "y":
            print("Nothing was deleted.")
            return 1
        dev.reset(root)
        print("Local data deleted. Run `pixi run dev` to start fresh.")
    return 0


def _scan(args) -> int:
    formats = {".md": scan.markdown, ".csv": scan.table}
    if args.report and args.report.suffix.lower() not in formats:
        raise project.ProjectError("The report's name has to end in .md or .csv.")
    if not args.folder.exists():
        raise project.ProjectError(f"{args.folder} doesn't exist.")
    found = scan.scan_folder(args.folder)
    if not found.programs and not found.unread:
        raise project.ProjectError(f"No .sas files in {args.folder}.")
    print(scan.summary(found))
    if args.report:
        args.report.write_text(formats[args.report.suffix.lower()](found), encoding="utf-8")
        print(f"\nReport saved to {args.report}")
    else:
        print("\nAdd `--report scan.md` for the details, or `--report scan.csv` for a spreadsheet.")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="statsforge")
    parser.add_argument("--version", action="version", version=f"statsforge {metadata.version('statsforge')}")
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("setup", help="prepare this copy for development")
    prepare.add_argument("--all-packs", action="store_true", help="install every pack, not only data science")
    run = commands.add_parser("dev", help="run everything on this computer")
    run.add_argument("--reload", action="store_true", help="restart the hub and gateway when their code changes")
    commands.add_parser("stop", help="stop anything that was left running")
    clean = commands.add_parser("reset", help="stop, then delete all local data")
    clean.add_argument("--yes", action="store_true", help="don't ask first")

    look = commands.add_parser("scan", help="report what a folder of SAS programs uses, without running them")
    look.add_argument("folder", type=Path)
    look.add_argument("--report", type=Path, help="save the details to a .md or .csv file")

    foundry = commands.add_parser("foundry", help="create and build packs").add_subparsers(dest="action", required=True)
    new = foundry.add_parser("new", help="create a pack")
    new.add_argument("name")
    new.add_argument("dependencies", nargs="*", help="packages to include, such as xgboost or 'polars=1.*'")
    foundry.add_parser("build", help="lock, install and check a pack").add_argument("name")

    pack = commands.add_parser("pack", help="manage finished packs").add_subparsers(dest="action", required=True)
    pack.add_parser("list", help="show packs and whether they are enabled")
    add = pack.add_parser("add", help="enable a pack")
    add.add_argument("name")
    add.add_argument("--org", help="also allow it for this organization")

    args = parser.parse_args(argv)
    try:
        if args.command == "scan":
            return _scan(args)
        root = project.find_root()
        if args.command in ("setup", "dev", "stop", "reset"):
            return _local(args, root)
        if args.command == "foundry" and args.action == "new":
            folder = project.new_pack(root, args.name, args.dependencies)
            print(f"Created {folder.relative_to(root)}. Next: statsforge foundry build {args.name}")
        elif args.command == "foundry":
            project.build_pack(root, args.name)
            print(f"Built {args.name}. Next: statsforge pack add {args.name} --org <organization>")
        elif args.action == "list":
            for name, version, enabled in project.list_packs(root):
                print(f"{name:24} {version:10} {'enabled' if enabled else 'not enabled'}")
        else:
            project.add_pack(root, args.name, args.org)
            print(f"Enabled {args.name}. Restart the hub to apply it.")
    except project.ProjectError as error:
        print(f"statsforge: {error}", file=sys.stderr)
        return 1
    return 0
