# archive_socet

Archives a SOCET SET 5.6.0 project to `\\gigas\DTM_Projects\Archiving\` from Windows. It stages the archive on the Desktop for inspection and verifies every file before removing the originals.

## Requirements

- Windows
- QGIS 3.32.1 / OSGeo4W (provides the Python 3.8+ environment configured in `archive_socet.bat`)
- Network credentials for `\\gigas\DTM_Projects`
- Free space on the Desktop drive for the whole archive

## Usage

Double-click `archive_socet.bat` (from the script folder or a shortcut/copy on the Desktop):

1. Enter your **Gigas network username** (e.g., `DOMAIN\username` or `username`) and **password** when prompted (characters are hidden as you type).
2. Pick one or more projects from the numbered list separated by spaces or commas (e.g., `1 3 4`).
3. Choose whether to run a dry run first `[y/N]`.
4. Inspect the staged Desktop folder(s) when they open, then enter `y` to upload to `\\gigas`.

*(When finished, the `.bat` automatically disconnects the `\\gigas\DTM_Projects` session so subsequent users do not inherit your credentials.)*

From a command prompt:

```
archive_socet.bat [<ProjectName> ...]
archive_socet.bat --dry-run [<ProjectName> ...]
```

`--dry-run` lists what would be deleted, gzipped and copied, without changing anything.

A batch stages every project on the Desktop, asks `Continue?` once for all of them, then moves them one at a time. The Desktop drive needs room for the whole batch.

## What it does

1. Checks that the sources and the network folder are reachable, and that no Desktop or network folder for the project exists.
2. **Permanently deletes** `*.tif_*` from `E:\Socet\data\<ProjectName>`, and `*.img_*` and `*.tif_*` from `E:\Socet\images\<ProjectName>`.
3. Copies the project to the Desktop, gzipping `.dte .dtp .dtf .img .tif .raw .cub` files, and verifies each by SHA-256 checksum.
4. Shows the sizes, opens the folder for inspection and asks `Continue?`. Only `y` or `yes` continues.
5. Copies the archive to the network and verifies each file.
6. Removes the originals from `E:\Socet` and the Desktop copy.
7. Deletes `C:\SOCET_SET_5.6.0\data\<ProjectName>.prj`.
8. Comments out the project's line in `location.list` and moves it to the top of the file.

## Output

```
\\gigas\DTM_Projects\Archiving\<ProjectName>\SS_560\
├── data\
│   ├── <ProjectName>.prj
│   └── <ProjectName>\
└── images\
    └── <ProjectName>\
```

## Configuration

- **Python / OSGeo4W path**: `OSGEO4W_ROOT` is set at the top of `archive_socet.bat` (`C:\Program Files\QGIS 3.32.1`). Update this path if using a different QGIS/OSGeo4W version.
- **Archive settings**: Source/network paths, gzipped file types, compression level (`GZIP_LEVEL`) and parallel files (`WORKERS`) are set at the top of `archive_socet.py`.

## Troubleshooting

- **`Failed to authenticate to \\gigas\DTM_Projects` or `WinError 1326`**: Re-run `archive_socet.bat` and verify your Gigas username (try `DOMAIN\username` if a plain username fails) and password.
- **`Not found`**: check the project name. Nothing was changed, for any project in the batch.
- **`already exists`**: rename or remove the Desktop or network project folder named in the message.
- **Answered no, or `FAILED`**: the project was not removed from E: (files from step 2 are already deleted). Fix any error, delete the folders named in the message and run again.
- **`Cannot reach`**: verify network connectivity to `\\gigas`. If running from an Administrator prompt, authenticate to `\\gigas\DTM_Projects` in that session first.
- **Permission errors under `C:\SOCET_SET_5.6.0`**: run from an Administrator Command Prompt. If you sign in as a different user, the archive is staged on that user's Desktop.
- **Steps to finish by hand**: the network archive is complete, but some cleanup failed. Do the listed items manually; don't rerun that project.

A backup of the device list is saved as `location.list.bak` before editing. Each run overwrites it.
