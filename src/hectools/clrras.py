"""Remove the computed outputs of a HEC-RAS project, keeping its inputs.

The project file (.prj) is read to find the plans and geometries, and only files
belonging to them are considered. Nothing is deleted unless --delete is given.

    clrras                                 preview, project found under the current folder
    clrras path\\to\\Model.prj               preview a given project
    clrras Model.prj --delete              delete, after a confirmation
    clrras Model.prj --plans p01 p05 --delete

Removed, per plan (NN = plan number)
    .pNN.hdf  .ONN  .rNN  .bNN  .bcoNN  .ic.oNN  .SedNN etc., compute message logs
    <Short Identifier>/PostProcessing.hdf and the .tif/.vrt maps beside it
Removed, shared by all plans (only when every plan is cleaned)
    .xNN  .cNN (geometry preprocessor), .dss (with .dsc/.dsd catalogues)
Kept unless asked for
    .gNN.hdf  .uNN.hdf   --input-hdf   may hold terrain/land cover links or gridded rainfall
    .rst                 --restart     may be the initial condition of another run
Always kept
    all text inputs, any file that an input file names, anything not recognised

Also usable from Python:

    from hectools import clrras
    prj = clrras.find_project("path/to/Model.prj")
    cleanup = clrras.collect(prj, plans={"p01"})
    failed = clrras.delete(cleanup)
"""
import argparse
import locale
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, List, Tuple

__all__ = ["ClrRasError", "Cleanup", "find_project", "collect", "locked", "delete", "main"]

PLAN_OUTPUT = re.compile(
    r"(?:p(\d\d)(?:\.tmp)?\.hdf"
    r"|p(\d\d)\.(?:computemsgs|comp_msgs)\.txt"
    r"|(?:o|r|b|bco|ic\.o|sed[a-z]*)(\d\d))$")
GEOM_OUTPUT = re.compile(r"[xc](\d\d)$")
INPUT_HDF = re.compile(r"[gu]\d\d\.hdf$")
RESTART = re.compile(r"p(\d\d)\..*\.rst$")
TEXT_INPUT = re.compile(r"(?:prj|rasmap|[pgufqswh]\d\d)$")
FLOW_INPUT = re.compile(r"[ufq]\d\d$")
PROJECT_DSS = {"dss", "dsc", "dsd"}
MAP_SUFFIXES = {".tif", ".vrt"}


class ClrRasError(Exception):
    """The project cannot be found or cleaned as asked."""


@dataclass
class Cleanup:
    """What collect() found: nothing on disk has changed yet."""

    project: Path
    files: List[Path] = field(default_factory=list)
    """Output files to delete."""
    result_dirs: List[Path] = field(default_factory=list)
    """RAS Mapper results folders, removed once empty."""
    kept: List[Tuple[Path, str]] = field(default_factory=list)
    """Files and folders that look like outputs but are kept, with the reason."""


def read_text(path):
    data = path.read_bytes()
    for encoding in ("utf-8-sig", locale.getpreferredencoding(False)):
        try:
            return data.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            pass
    return data.decode("latin-1")


def values(text, key):
    """All non-empty values of 'key=value' lines."""
    found = re.findall(rf"^{re.escape(key)}=(.*)$", text, re.MULTILINE)
    return [v.strip() for v in found if v.strip()]


def is_ras_project(path):
    # ESRI projection files also end in .prj
    with path.open("rb") as f:
        return b"Proj Title=" in f.read(200)


def find_project(target=".") -> Path:
    """The HEC-RAS project file given, or the only one under the folder given."""
    target = Path(target)
    if target.is_file():
        if target.suffix.lower() != ".prj" or not is_ras_project(target):
            raise ClrRasError(f"Not a HEC-RAS project file: {target}")
        return target.resolve()
    if not target.is_dir():
        raise ClrRasError(f"Not found: {target}")
    projects = sorted(p for p in target.rglob("*")
                      if p.suffix.lower() == ".prj" and p.is_file() and is_ras_project(p))
    if not projects:
        raise ClrRasError(f"No HEC-RAS project found under {target.resolve()}")
    if len(projects) > 1:
        raise ClrRasError("Several projects found, name one of them:\n  "
                          + "\n  ".join(map(str, projects)))
    return projects[0].resolve()


def collect(prj, plans: Iterable[str] = (), input_hdf=False, restart=False) -> Cleanup:
    """Find the outputs of the given plans (all plans if none are given)."""
    prj = Path(prj)
    folder, stem = prj.parent, prj.stem.lower() + "."
    text = read_text(prj)
    all_plans = {v.lower() for v in values(text, "Plan File")}
    geoms = {v.lower() for v in values(text, "Geom File")}
    wanted = {p.lower() for p in plans}
    if not all_plans:
        raise ClrRasError(f"{prj.name} lists no plans.")
    unknown = wanted - all_plans
    if unknown:
        raise ClrRasError(f"Not in {prj.name}: {', '.join(sorted(unknown))}. "
                          f"Plans: {', '.join(sorted(all_plans))}")
    plans = wanted or all_plans
    whole_project = plans == all_plans

    # "Surge1D.p01.hdf" -> "p01.hdf"; lower case, as HEC-RAS mixes .O01 and .o01
    files = {p: p.name.lower()[len(stem):] for p in sorted(folder.iterdir())
             if p.is_file() and not p.is_symlink() and p.name.lower().startswith(stem)}

    inputs = {ext: read_text(p) for p, ext in files.items() if TEXT_INPUT.match(ext)}
    input_text = "\n".join(inputs.values()).lower()
    # a flow file can refer to the project's own DSS file as just "dss"
    dss_is_input = any(v.lower() == "dss" for ext, t in inputs.items()
                       if FLOW_INPUT.match(ext) for v in values(t, "DSS File"))

    result = Cleanup(prj)
    delete_, kept = result.files, result.kept
    for path, ext in files.items():
        plan = PLAN_OUTPUT.match(ext)
        geom = GEOM_OUTPUT.match(ext)
        rst = RESTART.match(ext)
        if plan:
            number = "p" + next(g for g in plan.groups() if g)
            if number not in all_plans:
                kept.append((path, f"plan {number} is not in the project"))
                continue
            if number not in plans:
                continue
        elif geom:
            if "g" + geom[1] not in geoms:
                kept.append((path, f"geometry g{geom[1]} is not in the project"))
                continue
            if not whole_project:
                kept.append((path, "shared with other plans"))
                continue
        elif ext in PROJECT_DSS:
            if not whole_project:
                kept.append((path, "shared with other plans"))
                continue
            if dss_is_input:
                kept.append((path, "used as input by a flow file"))
                continue
        elif INPUT_HDF.match(ext):
            if not input_hdf:
                kept.append((path, "needs --input-hdf"))
                continue
        elif rst:
            if "p" + rst[1] not in plans:
                continue
            if not restart:
                kept.append((path, "needs --restart"))
                continue
        else:
            continue
        if path.name.lower() in input_text:
            kept.append((path, "named in an input file"))
            continue
        delete_.append(path)

    # RAS Mapper results: a folder named after the plan's Short Identifier
    owners = {}
    for ext, plan_text in inputs.items():
        if ext in all_plans:
            for name in values(plan_text, "Short Identifier"):
                owners.setdefault(name.lower(), set()).add(ext)
    for sub in sorted(folder.iterdir()):
        if sub.is_symlink() or not sub.is_dir() or not (sub / "PostProcessing.hdf").is_file():
            continue
        used_by = owners.get(sub.name.lower())
        if not used_by:
            kept.append((sub, "results folder of no plan in the project"))
        elif used_by <= plans:
            result.result_dirs.append(sub)
            for p in sorted(sub.iterdir()):
                if p.is_file() and (p.name.lower() == "postprocessing.hdf"
                                    or p.suffix.lower() in MAP_SUFFIXES):
                    delete_.append(p)
                else:
                    kept.append((p, "not recognised"))
        elif used_by & plans:
            kept.append((sub, "shared with other plans"))
    return result


def locked(path):
    """True if the file cannot be opened for writing, e.g. while HEC-RAS has it open."""
    try:
        with Path(path).open("r+b"):
            return False
    except OSError:
        return True


def delete(cleanup: Cleanup) -> List[Tuple[Path, OSError]]:
    """Delete the files, then the results folders left empty; return what failed."""
    failed = []
    for p in cleanup.files:
        try:
            p.unlink()
        except OSError as err:
            failed.append((p, err))
    for d in cleanup.result_dirs:
        if not any(d.iterdir()):
            try:
                d.rmdir()
            except OSError as err:
                failed.append((d, err))
    return failed


def size_text(n):
    return f"{n / 1e6:,.2f} MB" if n >= 1e4 else f"{n:,} B"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="clrras", description=__doc__.split("\n\nAlso usable")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", nargs="?", type=Path,
                    help=".prj file, or a folder holding one "
                         "(default: current folder; must be given with --delete)")
    ap.add_argument("--delete", action="store_true", help="delete the files (default: preview)")
    ap.add_argument("-y", "--yes", action="store_true", help="with --delete, skip the confirmation")
    ap.add_argument("--plans", nargs="+", default=[], metavar="pNN", help="clean only these plans")
    ap.add_argument("--input-hdf", action="store_true", help="also remove .gNN.hdf and .uNN.hdf")
    ap.add_argument("--restart", action="store_true", help="also remove .rst restart files")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")

    if args.delete and args.project is None:
        ap.error("name the project when using --delete")
    try:
        prj = find_project(args.project or Path("."))
        cleanup = collect(prj, args.plans, args.input_hdf, args.restart)
    except ClrRasError as err:
        print(err, file=sys.stderr)
        return 1

    print(f"Project: {prj}\n")
    sizes = {p: p.stat().st_size for p in cleanup.files}
    for p in cleanup.files:
        print(f"  {size_text(sizes[p]):>12}  {p.relative_to(prj.parent)}")
    print(f"{len(cleanup.files)} output files, {size_text(sum(sizes.values()))}")
    if cleanup.kept:
        print("\nKept:")
        for p, why in cleanup.kept:
            print(f"  {p.relative_to(prj.parent)}  ({why})")
    if not cleanup.files:
        return 0
    if not args.delete:
        print("\nPreview only. Add --delete to remove the files.")
        return 0

    in_use = [p for p in cleanup.files if locked(p)]
    if in_use:
        print("\nNothing deleted. These files are read-only or open (close HEC-RAS?):",
              *in_use, sep="\n  ", file=sys.stderr)
        return 1
    if not args.yes:
        try:
            answer = input(f"\nPermanently delete {len(cleanup.files)} files? [y/N] ")
        except EOFError:
            answer = ""
        if answer.strip().lower() not in ("y", "yes"):
            print("Nothing deleted.")
            return 0

    failed = delete(cleanup)
    for p, err in failed:
        print(f"Could not remove {p.name}: {err.strerror}", file=sys.stderr)
    failed_files = sum(1 for p, _ in failed if p in cleanup.files)
    print(f"Deleted {len(cleanup.files) - failed_files} files.")
    return 1 if failed_files else 0


if __name__ == "__main__":
    sys.exit(main())
