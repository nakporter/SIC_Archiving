"""Archive a SOCET SET project to the Desktop.

Usage:  python archive_socet.py <ProjectName>

Originals are only deleted after every file has been copied (or gzipped)
to the Desktop and verified by checksum.
"""
import gzip
import hashlib
import os
import shutil
import stat
import sys
from fnmatch import fnmatch
from pathlib import Path

DATA_ROOT = Path(r"E:\Socet\data")
IMAGES_ROOT = Path(r"E:\Socet\images")
SOCET_DATA = Path(r"C:\SOCET_SET_5.6.0\data")
LOCATION_LIST = Path(r"C:\SOCET_SET_5.6.0\internal_dbs\DEVICE\location.list")

GZIP_TYPES = {".dte", ".dtp", ".dtf", ".img", ".tif", ".raw", ".cub"}
CHUNK = 8 * 1024 * 1024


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


def delete_matching(folder, pattern):
    count = 0
    for f in folder.iterdir():
        if f.is_file() and fnmatch(f.name.lower(), pattern):
            remove(f)
            count += 1
    print(f"Deleted {count} {pattern} files from {folder}")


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
    opener = gzip.open if compress else open

    print(("  gzip  " if compress else "  copy  ") + str(src))
    with open(src, "rb") as fin, opener(dst, "xb") as fout:   # "x" = never overwrite
        shutil.copyfileobj(fin, fout, CHUNK)
    shutil.copystat(src, dst)   # keep the original timestamps

    with open(src, "rb") as original, opener(dst, "rb") as copy:
        if sha256(original) != sha256(copy):
            raise RuntimeError(f"Verification failed: {src}")


def archive_tree(src_dir, dst_dir):
    """Archive a whole folder. Returns the list of verified source files."""
    done = []
    dst_dir.mkdir(parents=True)
    for root, dirs, files in os.walk(src_dir, onerror=raise_error):
        out = dst_dir / Path(root).relative_to(src_dir)
        for d in dirs:
            (out / d).mkdir()
        for name in files:
            src = Path(root) / name
            archive_file(src, out / name)
            done.append(src)
    return done


def raise_error(error):
    raise error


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

    shutil.copy2(LOCATION_LIST, LOCATION_LIST.with_name("location.list.bak"))
    with open(LOCATION_LIST, "w", encoding="latin-1", newline="") as f:
        f.write("".join(moved + others))
    print(f"Updated {LOCATION_LIST} (backup: location.list.bak)")


def main():
    if len(sys.argv) != 2:
        sys.exit("Usage: python archive_socet.py <ProjectName>")
    project = sys.argv[1]

    # Guard against names that would point somewhere other than one project folder
    if project in ("", ".", "..") or any(c in project for c in '\\/:*?"<>|'):
        sys.exit(f"Invalid project name: {project!r}")

    data_dir = DATA_ROOT / project
    images_dir = IMAGES_ROOT / project
    prj = DATA_ROOT / f"{project}.prj"
    dest = get_desktop() / project

    # Check everything before changing anything
    for path in (data_dir, images_dir, prj, LOCATION_LIST):
        if not path.exists():
            sys.exit(f"Not found: {path}\nNothing was changed.")
    if dest.exists():
        sys.exit(f"{dest} already exists. Rename or remove it first.\nNothing was changed.")
    if not os.access(LOCATION_LIST, os.W_OK):
        sys.exit(f"Cannot write to {LOCATION_LIST}\nNothing was changed.")

    delete_matching(data_dir, "*.tif_*")
    delete_matching(images_dir, "*.img_*")
    delete_matching(images_dir, "*.tif_*")

    # Copy / gzip / verify. Any error here stops the script with originals intact.
    out_data = dest / "SS_560" / "data"
    out_images = dest / "SS_560" / "images"
    try:
        verified = archive_tree(data_dir, out_data / project)
        verified += archive_tree(images_dir, out_images / project)
        archive_file(prj, out_data / prj.name)
        verified.append(prj)
    except BaseException:
        print(f"\nFAILED. No project data was removed from E:.\n"
              f"Delete the partial folder {dest} before running again.")
        raise

    print(f"\nAll {len(verified)} files verified. Removing originals...")
    failed = []
    for f in verified:
        try:
            remove(f)
        except OSError as e:
            failed.append(str(e))
    for top in (data_dir, images_dir):
        for root, _, _ in os.walk(top, topdown=False):
            try:
                os.rmdir(root)   # only succeeds if the folder is empty
            except OSError as e:
                failed.append(str(e))

    socet_prj = SOCET_DATA / f"{project}.prj"
    try:
        if socet_prj.exists():
            remove(socet_prj)
            print(f"Deleted {socet_prj}")
        else:
            print(f"WARNING: {socet_prj} not found")
        update_location_list(project)
    except OSError as e:
        failed.append(str(e))

    if failed:
        print("\nThe archive is complete, but these steps need to be finished by hand:")
        print("\n".join(failed))
        sys.exit(1)
    print(f"\nDone. Archive is at {dest}")


if __name__ == "__main__":
    main()
