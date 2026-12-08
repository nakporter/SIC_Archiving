# SIC_Archiving
Script repository for arching SIC projects
# archive_socet

Archives a SOCET SET 5.6.0 project to the Desktop on Windows, verifying every file before removing the originals.

## Requirements

- Windows
- Python 3.8 or newer (standard library only)
- Free space on the Desktop drive for the whole archive

## Usage

Close SOCET SET, then run:

```
python archive_socet.py <ProjectName>
```



## What it does

1. Checks that the project folders, `.prj` file and `location.list` exist, and that the Desktop project folder does not.
2. **Permanently deletes** `*.tif_*` from `E:\Socet\data\<ProjectName>`, and `*.img_*` and `*.tif_*` from `E:\Socet\images\<ProjectName>`.
3. Copies the project to the Desktop, gzipping `.dte .dtp .dtf .img .tif .raw .cub` files.
4. Verifies every file against its original by SHA-256 checksum.
5. Removes the originals from `E:\Socet`.
6. Deletes `C:\SOCET_SET_5.6.0\data\<ProjectName>.prj`.
7. Comments out the project's line in `location.list` and moves it to the top of the file.

## Output

```
Desktop\<ProjectName>\SS_560\
├── data\
│   ├── <ProjectName>.prj
│   └── <ProjectName>\
└── images\
    └── <ProjectName>\
```

## Configuration

Paths and gzipped file types are set at the top of `archive_socet.py`.

## Troubleshooting

- **`Not found`**: check the project name. Nothing was changed.
- **`already exists`**: rename or remove the Desktop project folder.
- **`FAILED`**: the project was not removed from E: (files from step 2 are already deleted). Fix the error, delete the partial Desktop folder and run again.
- **Permission errors under `C:\SOCET_SET_5.6.0`**: run from an Administrator Command Prompt. If you sign in as a different user, the archive goes to that user's Desktop.
- **Steps to finish by hand**: the archive is complete, but some cleanup failed. Do the listed items manually; don't rerun the script.

A backup of the device list is saved as `location.list.bak` before editing. Each run that edits the list overwrites it.
