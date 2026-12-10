r"""Archive SOCET SET projects to the network, staging them on the Desktop.

Usage:  python archive_socet.py [--dry-run] [--user USER] [<ProjectName> ...]

With no project names, a numbered menu of projects is shown.

Prepro folders: if \\gigas\DTM_Projects\<ProjectName> exists it is packed into one
<ProjectName>.tar.gz in Archiving\Gigas_prepro_archive, and the folder is deleted
after the copy is verified. A project with no such folder is simply skipped.

Network login: if \\gigas\DTM_Projects is not already reachable, you are asked
for a username and password. Pass --user to log in as a specific account
(e.g. --user DOMAIN\\username). The password is always typed at a hidden
prompt, never on the command line, and the login is removed when the script
ends. A connection that existed before the script started is left alone.

Originals are only deleted after you answer "y" to Continue and the network
copy has been verified by checksum.
"""
import argparse
import gzip
import hashlib
import os
import shutil
import stat
import subprocess
import sys
import tarfile
from concurrent.futures import ThreadPoolExecutor
from fnmatch import fnmatch
from pathlib import Path

DATA_ROOT = Path(r"E:\Socet\data")
IMAGES_ROOT = Path(r"E:\Socet\images")
SOCET_DATA = Path(r"C:\SOCET_SET_5.6.0\data")
LOCATION_LIST = Path(r"C:\SOCET_SET_5.6.0\internal_dbs\DEVICE\location.list")

NETWORK_SHARE = r"\\gigas\DTM_Projects"
GIGAS_ROOT = Path(NETWORK_SHARE)
NETWORK_ROOT = GIGAS_ROOT / "Archiving"
PREPRO_ARCHIVE = NETWORK_ROOT / "Gigas_prepro_archive"

GZIP_TYPES = {".dte", ".dtp", ".dtf", ".img", ".tif", ".raw", ".cub"}
CHUNK = 8 * 1024 * 1024
GZIP_LEVEL = 1   # 1 = fastest, 9 = smallest
WORKERS = 4      # files compressed at the same time


def get_desktop():
    """Return the real Desktop folder (it may be redirected, e.g. to OneDrive)."""
    try:
        import winreg
        key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            return Path(os.path.expandvars(winreg.QueryValueEx(k, "Desktop")[0]))
    except (ImportError, OSError):
        return Path.home() / "Desktop"


def remove(path):
    """Delete a file, even if it is read-only (like rm -f)."""
    os.chmod(path, stat.S_IWRITE)
    os.remove(path)


def connect_share(user=None):
    """Log in to the network share if needed.

    Returns True if this script made the connection (so it must remove it).
    Windows asks for the password itself, at a hidden prompt.
    """
    if user is None and NETWORK_ROOT.is_dir():
        return False   # already connected, e.g. by the .bat file or Explorer
    if user is None:
        print(f"Cannot reach {NETWORK_ROOT}. Log in with your gigas account.")
        user = input("Username (e.g. DOMAIN\\username): ").strip()
        if not user:
            sys.exit("No username given. Nothing was changed.")
    print(f"Connecting to {NETWORK_SHARE} as {user}...")
    result = subprocess.run(["net", "use", NETWORK_SHARE, f"/user:{user}", "*"])
    if result.returncode != 0:
        sys.exit(f"Could not log in to {NETWORK_SHARE}. Nothing was changed.")
    return True


def disconnect_share():
    subprocess.run(["net", "use", NETWORK_SHARE, "/delete", "/y"], capture_output=True)


def junk_files(data_dir, images_dir):
    """The *.tif_* and *.img_* files that are deleted rather than archived."""
    rules = ((data_dir, ["*.tif_*"]), (images_dir, ["*.img_*", "*.tif_*"]))
    return [f for folder, patterns in rules for f in folder.iterdir()
            if f.is_file() and any(fnmatch(f.name.lower(), p) for p in patterns)]


def sha256(stream):
    digest = hashlib.sha256()
    while chunk := stream.read(CHUNK):
        digest.update(chunk)
    return digest.hexdigest()


def archive_file(src, dst):
    """Copy or gzip src to dst, then verify the result against the original."""
    compress = src.suffix.lower() in GZIP_TYPES
    if compress:
        dst = dst.with_name(dst.name + ".gz")

    # one write per line, so parallel workers do not run lines together
    print(("  gzip  " if compress else "  copy  ") + f"{src}\n", end="")
    if compress:                                      # "x" = never overwrite
        fout = gzip.open(dst, "xb", compresslevel=GZIP_LEVEL)
    else:
        fout = open(dst, "xb")
    with open(src, "rb") as fin, fout:
        shutil.copyfileobj(fin, fout, CHUNK)
    shutil.copystat(src, dst)   # keep the original timestamps

    opener = gzip.open if compress else open
    with open(src, "rb") as original, opener(dst, "rb") as copy:
        if sha256(original) != sha256(copy):
            raise RuntimeError(f"Verification failed: {src}")


def plan_tree(src_dir, dst_dir):
    """Create the folders under dst_dir and return the (source, target) pairs."""
    jobs = []
    dst_dir.mkdir(parents=True)
    for root, dirs, files in os.walk(src_dir, onerror=raise_error):
        out = dst_dir / Path(root).relative_to(src_dir)
        for d in dirs:
            (out / d).mkdir()
        jobs += [(Path(root) / name, out / name) for name in files]
    return jobs


def raise_error(error):
    raise error


def snapshot(*paths):
    """Return {file: (size, modified time)} for files and everything in folders."""
    result = {}
    for path in paths:
        if path.is_file():
            files = [path]
        else:
            files = [Path(root) / n
                     for root, _, names in os.walk(path, onerror=raise_error)
                     for n in names]
        for f in files:
            info = f.stat()
            result[f] = (info.st_size, info.st_mtime_ns)
    return result


def total_size(files):
    return sum(size for size, _ in files.values())


def readable(size):
    for unit in ("bytes", "KB", "MB", "GB"):
        if size < 1024:
            return f"{size:,.1f} {unit}"
        size /= 1024
    return f"{size:,.1f} TB"


def file_hash(path):
    with open(path, "rb") as f:
        return sha256(f)


def upload(src_dir, dst_dir, checksums):
    """Copy the staged archive to the network and verify every file."""
    dst_dir.mkdir()
    for root, dirs, _ in os.walk(src_dir, onerror=raise_error):
        out = dst_dir / Path(root).relative_to(src_dir)
        for d in dirs:
            (out / d).mkdir()
    for i, (rel, expected) in enumerate(checksums.items(), 1):
        print(f"  upload {i}/{len(checksums)}  {rel}")
        shutil.copyfile(src_dir / rel, dst_dir / rel)
        if file_hash(dst_dir / rel) != expected:
            raise RuntimeError(f"Network verification failed: {rel}")
        shutil.copystat(src_dir / rel, dst_dir / rel)


class HashingReader:
    """File wrapper that checksums everything read through it."""

    def __init__(self, f):
        self.f = f
        self.digest = hashlib.sha256()

    def read(self, size=-1):
        data = self.f.read(size)
        self.digest.update(data)
        return data


def add_entry(tar, path, arcname, expected):
    """Add one file, folder or link to the archive and record what it should hold."""
    info = tar.gettarinfo(str(path), arcname)
    if info is None:
        raise RuntimeError(f"Cannot archive (unsupported file type): {path}")
    if info.isreg():
        with open(path, "rb") as f:
            reader = HashingReader(f)
            tar.addfile(info, reader)
        expected[arcname] = (info.size, reader.digest.hexdigest())
    else:
        tar.addfile(info)
        expected[arcname] = None


def verify_tar_gz(path, expected):
    """Read the archive back and check every item against `expected`."""
    seen = set()
    with tarfile.open(path, "r:gz") as tar:
        for member in tar:
            if member.name not in expected:
                raise RuntimeError(f"Unexpected item in {path}: {member.name}")
            seen.add(member.name)
            want = expected[member.name]
            if want is not None:
                with tar.extractfile(member) as f:
                    if (member.size, sha256(f)) != want:
                        raise RuntimeError(f"Verification failed: {member.name} in {path}")
    missing = sorted(set(expected) - seen)
    if missing:
        raise RuntimeError(f"{len(missing)} items missing from {path}, e.g. {missing[0]}")


def make_tar_gz(src_dir, dst, arc_root):
    """Pack src_dir into the single file dst (.tar.gz) as arc_root/..., then verify it.

    Each file is checksummed while it is read, and the finished archive is read
    back and compared, so the source is only read once.
    """
    expected = {}
    dst.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(dst, "x:gz", compresslevel=GZIP_LEVEL) as tar:   # "x" = never overwrite
        add_entry(tar, src_dir, arc_root, expected)
        for root, dirs, files in os.walk(src_dir, onerror=raise_error):
            rel = Path(root).relative_to(src_dir)
            for name in dirs + files:
                add_entry(tar, Path(root) / name, (Path(arc_root) / rel / name).as_posix(),
                          expected)
                if len(expected) % 1000 == 0:
                    print(f"  ...{len(expected):,} items packed")
    verify_tar_gz(dst, expected)
    print(f"  packed {len(expected):,} items into {dst}")


def upload_file(src, dst, expected_hash):
    """Copy one file to the network (never overwriting) and verify it."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    print(f"  upload  {dst}")
    with open(src, "rb") as fin, open(dst, "xb") as fout:
        shutil.copyfileobj(fin, fout, CHUNK)
    if file_hash(dst) != expected_hash:
        raise RuntimeError(f"Network verification failed: {dst}")
    shutil.copystat(src, dst)


def remove_tree(top):
    """Delete a folder and everything in it. Returns a list of failures."""
    failed = []
    for root, _, files in os.walk(top, topdown=False):
        for name in files:
            try:
                remove(Path(root) / name)
            except OSError as e:
                failed.append(str(e))
        try:
            os.rmdir(root)   # only succeeds if the folder is empty
        except OSError as e:
            failed.append(str(e))
    return failed


def update_location_list(project):
    """Comment out the project's line(s) and move them to the top of the file."""
    with open(LOCATION_LIST, encoding="latin-1", newline="") as f:
        lines = f.read().splitlines(keepends=True)

    matches, others = [], []
    for line in lines:
        (matches if line.split()[:1] == [project] else others).append(line)

    if not matches:
        print(f"WARNING: no active line for {project} in {LOCATION_LIST}")
        return

    eol = "\r\n" if lines[0].endswith("\r\n") else "\n"
    moved = ["#" + m.rstrip("\r\n") + eol for m in matches]

    with open(LOCATION_LIST, "w", encoding="latin-1", newline="") as f:
        f.write("".join(moved + others))
    print(f"Updated {LOCATION_LIST}")


class Project:
    def __init__(self, name):
        self.name = name
        self.data_dir = DATA_ROOT / name
        self.images_dir = IMAGES_ROOT / name
        self.prj = DATA_ROOT / f"{name}.prj"
        self.dest = get_desktop() / name
        self.network_dest = NETWORK_ROOT / name
        # The project's pre-processing folder on gigas, packed into one .tar.gz
        self.prepro_dir = GIGAS_ROOT / name
        self.prepro_stage = get_desktop() / f"{name}.tar.gz"
        self.prepro_target = PREPRO_ARCHIVE / f"{name}.tar.gz"
        self.prepro_started = False
        self.prepro_staged = False
        self.prepro_size_start = self.prepro_size_archive = 0

    @property
    def has_prepro(self):
        """True if the gigas folder exists (only meaningful once logged in)."""
        return self.prepro_dir.is_dir()

    def sources(self):
        return snapshot(self.data_dir, self.images_dir, self.prj)

    def problems(self):
        """Reasons this project cannot be archived (empty list if none)."""
        # Guard against names that would point somewhere other than one folder.
        # "Archiving" is refused because it is the archive itself, and the
        # prepro step deletes \\gigas\DTM_Projects\<ProjectName>.
        if (self.name in ("", ".", "..") or any(c in self.name for c in '\\/:*?"<>|')
                or self.name.lower() == NETWORK_ROOT.name.lower()):
            return [f"Invalid project name: {self.name!r}"]
        found = [f"Not found: {p}" for p in (self.data_dir, self.images_dir, self.prj)
                 if not p.exists()]
        if self.network_dest.exists():
            found.append(f"Already archived: {self.network_dest} exists")
        if self.dest.exists():
            found.append(f"Already exists: {self.dest}")
        if self.has_prepro:
            found += [f"Already exists: {p}" for p in (self.prepro_stage, self.prepro_target)
                      if p.exists()]
        return found

    def leftovers(self):
        """Things this run may have created that must be deleted before a re-run."""
        paths = [self.network_dest, self.dest]
        if self.prepro_started:
            paths += [self.prepro_target, self.prepro_stage]
        return [str(p) for p in paths if p.exists()]

    def dry_run(self):
        junk = junk_files(self.data_dir, self.images_dir)
        keep = {f: v for f, v in self.sources().items() if f not in junk}
        print(f"\n=== {self.name} (dry run) ===")
        for f in junk:
            print(f"  delete  {f}")
        for f in keep:
            print(("  gzip    " if f.suffix.lower() in GZIP_TYPES else "  copy    ") + str(f))
        print(f"  {len(junk)} files to delete, {len(keep)} to archive "
              f"({readable(total_size(keep))} before gzip)")
        print(f"  Destination: {self.network_dest}")
        if self.has_prepro:
            snap = snapshot(self.prepro_dir)
            print(f"  Prepro: pack {self.prepro_dir} ({len(snap)} files, "
                  f"{readable(total_size(snap))}) into {self.prepro_target}, "
                  f"then delete that folder")
        else:
            print(f"  Prepro: no folder at {self.prepro_dir} (skipped)")

    def stage_prepro(self):
        """Pack the gigas folder into one verified .tar.gz on the Desktop."""
        print(f"Packing {self.prepro_dir} ...")
        self.prepro_started = True
        self.prepro_snapshot = snapshot(self.prepro_dir)
        self.prepro_size_start = total_size(self.prepro_snapshot)
        make_tar_gz(self.prepro_dir, self.prepro_stage, self.name)
        self.prepro_size_archive = self.prepro_stage.stat().st_size
        self.prepro_hash = file_hash(self.prepro_stage)
        self.prepro_staged = True

    def stage(self):
        """Pack the prepro folder, clean up, then copy / gzip / verify onto the Desktop."""
        print(f"\n=== {self.name} ===")
        if self.has_prepro:
            # Read-only on gigas, so do it before anything is changed on E:
            self.stage_prepro()
        else:
            print(f"No folder at {self.prepro_dir}, skipping the prepro archive.")

        self.size_start = total_size(self.sources())
        junk = junk_files(self.data_dir, self.images_dir)
        for f in junk:
            remove(f)
        print(f"Deleted {len(junk)} *.tif_* / *.img_* files")
        self.originals = self.sources()

        out_data = self.dest / "SS_560" / "data"
        out_images = self.dest / "SS_560" / "images"
        jobs = plan_tree(self.data_dir, out_data / self.name)
        jobs += plan_tree(self.images_dir, out_images / self.name)
        jobs.append((self.prj, out_data / self.prj.name))
        with ThreadPoolExecutor(WORKERS) as pool:
            list(pool.map(lambda job: archive_file(*job), jobs))   # raises on error
        self.verified = [src for src, _ in jobs]

        staged = snapshot(self.dest)
        self.size_archive = total_size(staged)
        self.checksums = {f.relative_to(self.dest): file_hash(f) for f in staged}

    def finish(self):
        """Upload, verify, then remove originals. Returns steps left to do by hand."""
        print(f"\n=== {self.name} ===")
        upload(self.dest, self.network_dest, self.checksums)
        if self.prepro_staged:
            upload_file(self.prepro_stage, self.prepro_target, self.prepro_hash)

        # Nothing is deleted until both copies are on the network and nothing moved
        if self.sources() != self.originals:
            raise RuntimeError("The files on E: changed since they were archived.")
        if self.prepro_staged and snapshot(self.prepro_dir) != self.prepro_snapshot:
            raise RuntimeError(f"{self.prepro_dir} changed since it was archived.")

        print("Network copies verified. Removing originals and the Desktop copies...")
        failed = []
        for f in self.verified + [self.dest / rel for rel in self.checksums]:
            try:
                remove(f)
            except OSError as e:
                failed.append(str(e))
        for top in (self.data_dir, self.images_dir, self.dest):
            for root, _, _ in os.walk(top, topdown=False):
                try:
                    os.rmdir(root)   # only succeeds if the folder is empty
                except OSError as e:
                    failed.append(str(e))

        if self.prepro_staged:
            print(f"Deleted {self.prepro_dir}")
            failed += remove_tree(self.prepro_dir)
            try:
                remove(self.prepro_stage)
            except OSError as e:
                failed.append(str(e))

        socet_prj = SOCET_DATA / f"{self.name}.prj"
        try:
            if socet_prj.exists():
                remove(socet_prj)
                print(f"Deleted {socet_prj}")
            else:
                print(f"WARNING: {socet_prj} not found")
            update_location_list(self.name)
        except OSError as e:
            failed.append(str(e))
        return failed


def yes(question):
    return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")


def choose_projects():
    """Show a numbered menu of projects and return the chosen names."""
    names = sorted((p.stem for p in DATA_ROOT.glob("*.prj") if (DATA_ROOT / p.stem).is_dir()),
                   key=str.lower)
    if not names:
        sys.exit(f"No projects found in {DATA_ROOT}")
    for i, name in enumerate(names, 1):
        print(f"{i:3}. {name}")
    answer = input("\nNumbers to archive (e.g. 1 3 4), or Enter to quit: ")
    picks = answer.replace(",", " ").split()
    if not all(n.isdecimal() and 1 <= int(n) <= len(names) for n in picks):
        sys.exit("Invalid selection. Nothing was changed.")
    return [names[int(n) - 1] for n in picks]


def main():
    parser = argparse.ArgumentParser(
        description="Archive SOCET SET projects to \\\\gigas, staging them on the Desktop.")
    parser.add_argument("projects", nargs="*", metavar="ProjectName",
                        help="projects to archive (omit for a numbered menu)")
    parser.add_argument("--dry-run", action="store_true",
                        help="list what would be done without changing anything")
    parser.add_argument("--user", metavar="USER",
                        help="log in to gigas as this account (password is asked for)")
    args = parser.parse_args()

    names, dry = args.projects, args.dry_run
    if not names:
        names = choose_projects()
        if not names:
            return
        dry = dry or yes("Dry run only?")
    # Drop repeats (Windows names are not case sensitive)
    names = list({n.lower(): n for n in names}.values())
    projects = [Project(n) for n in names]

    connected = connect_share(args.user)
    try:
        run(projects, dry)
    finally:
        if connected:
            disconnect_share()


def run(projects, dry):
    # Check everything before changing anything
    problems = [msg for p in projects for msg in p.problems()]
    if not NETWORK_ROOT.is_dir():
        problems.append(f"Cannot reach {NETWORK_ROOT}")
    if not os.access(LOCATION_LIST, os.W_OK):
        problems.append(f"Missing or not writable: {LOCATION_LIST}")
    if problems:
        sys.exit("\n".join(problems) + "\nNothing was changed.")

    if dry:
        for p in projects:
            p.dry_run()
        print("\nDry run only. Nothing was changed.")
        return

    errors, staged = [], []
    for p in projects:
        try:
            p.stage()
            staged.append(p)
        except Exception as e:
            errors.append(f"{p.name}: staging failed, originals kept. Delete before "
                          f"running again: {', '.join(p.leftovers())} ({e})")
            print(errors[-1])

    if staged:
        print("\nVerified and ready to move (before cleanup -> compressed):")
        for p in staged:
            line = f"  {p.name}: {readable(p.size_start)} -> {readable(p.size_archive)}"
            if p.prepro_staged:
                line += (f"   | prepro: {readable(p.prepro_size_start)} -> "
                         f"{readable(p.prepro_size_archive)}")
            print(line)
        print(f"  TOTAL: {readable(sum(p.size_start + p.prepro_size_start for p in staged))} -> "
              f"{readable(sum(p.size_archive + p.prepro_size_archive for p in staged))}")
        for p in staged:
            print(f"\nInspect: {p.dest}")
            if p.prepro_staged:
                print(f"         {p.prepro_stage}")
            if hasattr(os, "startfile"):   # Windows: open it in Explorer
                os.startfile(p.dest)

        doomed = [p.prepro_dir for p in staged if p.prepro_staged]
        if doomed:
            print(f"\nOnce the move is verified, these folders will be DELETED from {NETWORK_SHARE}:")
            for d in doomed:
                print(f"  {d}")

        if not yes(f"\nContinue and move {len(staged)} project(s) to {NETWORK_ROOT}?"):
            print("Stopped. Originals are still on E: and gigas. Delete the Desktop copies "
                  "before running again.")
            staged = []

    if staged:
        shutil.copy2(LOCATION_LIST, LOCATION_LIST.with_name("location.list.bak"))
    for p in staged:
        try:
            failed = p.finish()
            if failed:
                errors.append(f"{p.name}: archived, finish by hand:\n  " + "\n  ".join(failed))
            else:
                print(f"Done. Archive is at {p.network_dest}")
        except Exception as e:
            errors.append(f"{p.name}: move failed, originals kept. Delete before running "
                          f"again: {', '.join(p.leftovers())} ({e})")
            print(errors[-1])

    if errors:
        sys.exit("\nPROBLEMS:\n" + "\n".join(errors))


if __name__ == "__main__":
    main()
