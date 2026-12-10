# archive_socet

Archives a SOCET SET 5.6.0 project to `\\gigas\DTM_Projects\Archiving\` from Windows. It stages the archive on the Desktop for inspection and verifies every file before removing the originals.

## Requirements

- Windows
- Python 3.8 or newer (standard library only)
- Free space on the Desktop drive for the whole archive
- Write access to `\\gigas\DTM_Projects\Archiving\`

## Usage

Close SOCET SET, then double-click `archive_socet.bat` and pick projects by number (e.g. `1 3 4`). Keep the `.bat` in the same folder as the script.

From a command prompt:

```
python PathToScript\archive_socet.py <ProjectName> [<ProjectName> ...]
python PathToScript\archive_socet.py --dry-run <ProjectName>
python PathToScript\archive_socet.py --user DOMAIN\username <ProjectName> [<ProjectName> ...]
```

`--dry-run` lists what would be deleted, gzipped and copied, without changing anything.

### gigas login

- If `\\gigas\DTM_Projects` is already reachable (for example the `.bat` file or Explorer connected to it), the script uses that connection and asks for nothing.
- If it isn't, the script asks for your gigas username, then Windows asks for the password at a hidden prompt.
- `--user DOMAIN\username` skips the username question and logs in as that account.
- The password is never taken on the command line or saved. When the script ends, it removes the login it made, so the next person doesn't inherit it. A connection that was there before is left alone.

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

Paths, gzipped file types, compression level (`GZIP_LEVEL`) and parallel files (`WORKERS`) are set at the top of `archive_socet.py`.

## Troubleshooting

- **`Not found`**: check the project name. Nothing was changed, for any project in the batch.
- **`already exists`**: rename or remove the Desktop or network project folder named in the message.
- **Answered no, or `FAILED`**: the project was not removed from E: (files from step 2 are already deleted). Fix any error, delete the folders named in the message and run again.
- **`Cannot reach`**: check that you can open the network folder in Explorer. An Administrator prompt may need you to sign in to the share again.
- **`Could not log in`**: wrong username or password. Windows allows only one login per server, so if `net use` reports error 1219, run `net use \\gigas\DTM_Projects /delete` (or `net use * /delete`) and try again.
- **Permission errors under `C:\SOCET_SET_5.6.0`**: run from an Administrator Command Prompt. If you sign in as a different user, the archive is staged on that user's Desktop.
- **Steps to finish by hand**: the network archive is complete, but some cleanup failed. Do the listed items manually; don't rerun that project.

A backup of the device list is saved as `location.list.bak` before editing. Each run overwrites it.
