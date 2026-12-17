"""The hectools command: runs a tool, or shows the version and the list of tools.

    hectools clrras Model.prj --delete    same as: clrras Model.prj --delete
    hectools clrras -h                    the tool's own help
"""
import argparse
import importlib
import sys

from . import __version__

TOOLS = {
    "clrras": "remove the computed outputs of a HEC-RAS project, keeping its inputs",
}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv and argv[0] in TOOLS:
        # each tool parses its own arguments, -h included
        return importlib.import_module(f"hectools.{argv[0]}").main(argv[1:])

    tools = "\n".join(f"  {name:<10}{about}" for name, about in TOOLS.items())
    ap = argparse.ArgumentParser(
        prog="hectools",
        usage="hectools [-h] [-v] [tool [args ...]]",
        description="Tools for HEC-RAS projects.",
        epilog=f"tools (hectools <tool> -h for a tool's help):\n{tools}",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-v", "--version", action="version", version=f"hectools {__version__}")
    ap.add_argument("tool", nargs="?", help=argparse.SUPPRESS)
    args, _ = ap.parse_known_args(argv)
    if args.tool:
        ap.error(f"unknown tool '{args.tool}' (choose from {', '.join(TOOLS)})")
    ap.print_help()
    return 0
