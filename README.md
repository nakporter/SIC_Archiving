# archive_socet

Archives a SOCET SET 5.6.0 project to `\\gigas\DTM_Projects\Archiving\` from Windows. It also packs the project's pre-processing folder, `\\gigas\DTM_Projects\<ProjectName>`, into one `.tar.gz` in `Archiving\Gigas_prepro_archive\`. Everything is staged on the Desktop for inspection and verified before any originals are removed.

## Requirements

- Windows
- Python 3.8 or newer (standard library only)
- Free space on the Desktop drive for the whole batch: the SOCET archive plus the packed prepro folders
- A gigas account that can write to `\\gigas\DTM_Projects\Archiving\` and delete `\\gigas\DTM_Projects\<ProjectName>`

## Install

Put `archive_socet.py` and `archive_socet.bat` together in one folder that every user can read, for example `C:\SOCET_Archiving\`. The `.bat` runs the script from its own folder, so nothing depends on which user is logged in or where the folder is.

Optional: right-click `archive_socet.bat`, choose Send to > Desktop (create shortcut), and each user can launch it from their own Desktop.

The script stages the archive on the Desktop of whoever runs it.

## Usage

Close SOCET SET, then double-click `archive_socet.bat` and pick projects by number (e.g. `1 3 4`). Keep the `.bat` in the same folder as the script.

From a command prompt:

```
python PathToScript\archive_socet.py <ProjectName> [<ProjectName> ...]
python PathToScript\archive_socet.py --dry-run <ProjectName>
python PathToScript\archive_socet.py --user DOMAIN\username <ProjectName> [<ProjectName> ...]
```

`--dry-run` lists what would be deleted, gzipped, packed and copied, without changing anything.

A batch stages every project on the Desktop, asks `Continue?` once for all of them, then moves them one at a time. The Desktop drive needs room for the whole batch.

### gigas login

- If `\\gigas\DTM_Projects` is already reachable (for example the `.bat` file or Explorer connected to it), the script uses that connection and asks for nothing.
- If it isn't, the script asks for your gigas username, then Windows asks for the password at a hidden prompt.
- `--user DOMAIN\username` skips the username question and logs in as that account.
- The password is never taken on the command line or saved. When the script ends, it removes the login it made, so the next person doesn't inherit it. A connection that was there before is left alone.

## What it does

1. Checks everything before changing anything. A problem with any project in the batch stops the run with nothing changed:
   - the E: folders and `.prj` exist and the network folder is reachable
   - `Archiving\<ProjectName>` does **not** already exist (otherwise the project is already archived)
   - there is no Desktop copy and no `Gigas_prepro_archive\<ProjectName>.tar.gz` yet
   - the project isn't named `Archiving`
2. If `\\gigas\DTM_Projects\<ProjectName>` exists, packs the whole folder into one `<ProjectName>.tar.gz` on the Desktop and verifies it by reading it back and checking every file. This only reads from gigas. If there is no such folder, this step is skipped and the project carries on.
3. **Permanently deletes** `*.tif_*` from `E:\Socet\data\<ProjectName>`, and `*.img_*` and `*.tif_*` from `E:\Socet\images\<ProjectName>`.
4. Copies the SOCET project to the Desktop, gzipping `.dte .dtp .dtf .img .tif .raw .cub` files, and verifies each by SHA-256 checksum.
5. Shows the sizes, opens the folder for inspection, lists the gigas folders that will be deleted and asks `Continue?`. Only `y` or `yes` continues.
6. Copies the SOCET archive to `Archiving\<ProjectName>` and the `.tar.gz` to `Archiving\Gigas_prepro_archive\`, and verifies every file by checksum. `Gigas_prepro_archive` is created if it doesn't exist.
7. Checks that nothing changed on E: or in the gigas folder since they were archived. If anything changed, nothing is deleted.
8. Removes the originals from `E:\Socet`, **deletes `\\gigas\DTM_Projects\<ProjectName>`**, and removes the Desktop copies.
9. Deletes `C:\SOCET_SET_5.6.0\data\<ProjectName>.prj`.
10. Comments out the project's line in `location.list` and moves it to the top of the file.

## Output

```
\\gigas\DTM_Projects\Archiving\
├── <ProjectName>\SS_560\
│   ├── data\
│   │   ├── <ProjectName>.prj
│   │   └── <ProjectName>\
│   └── images\
│       └── <ProjectName>\
└── Gigas_prepro_archive\
    └── <ProjectName>.tar.gz      (contains <ProjectName>\...)
```

## Configuration

Paths, gzipped file types, compression level (`GZIP_LEVEL`) and parallel files (`WORKERS`) are set at the top of `archive_socet.py`. `WORKERS` applies to the SOCET files; each prepro folder is packed as one stream, so a large folder takes a while (progress is shown every 1000 items).

## Troubleshooting

- **`Not found`**: check the project name. Nothing was changed, for any project in the batch.
- **`Already archived`**: `Archiving\<ProjectName>` already exists on gigas. Nothing was changed.
- **`already exists`**: rename or remove the Desktop or network item named in the message.
- **Answered no, or `PROBLEMS`**: originals are kept on E: and on gigas (files from step 3 are already deleted). Fix any error, delete the items named in the message and run again.
- **`changed since it was archived`**: someone changed files on E: or in the gigas folder while the script ran, so nothing was deleted. Delete the items named in the message and run again.
- **`Cannot reach`**: check that you can open the network folder in Explorer. An Administrator prompt may need you to sign in to the share again.
- **`Could not log in`**: wrong username or password. Windows allows only one login per server, so if `net use` reports error 1219, run `net use \\gigas\DTM_Projects /delete` (or `net use * /delete`) and try again.
- **Permission errors under `C:\SOCET_SET_5.6.0`**: run from an Administrator Command Prompt. If you sign in as a different user, the archive is staged on that user's Desktop.
- **Steps to finish by hand**: the network archive is complete, but some cleanup failed, for example a file in the gigas folder was open. Do the listed items manually; don't rerun that project.

A backup of the device list is saved as `location.list.bak` before editing. Each run overwrites it.
