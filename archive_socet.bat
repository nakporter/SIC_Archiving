@echo off
echo ============================================================================
echo   SOCET SET Project Archiver
echo ============================================================================
echo  1. Enter your Gigas network username and password when prompted.
echo  2. Pick one or more projects from the numbered list (e.g., 1 3 4).
echo  3. Choose whether to run a dry run first [y/N].
echo  4. Inspect the staged Desktop folder(s), then confirm upload to \\gigas.
echo ============================================================================
echo.

REM 1. Prompt for Gigas credentials and connect to the share
set /p "GIGAS_USER=Enter Gigas username (e.g. DOMAIN\username or username): "
net use "\\gigas\DTM_Projects" /user:%GIGAS_USER% *
if errorlevel 1 (
    echo.
    echo Failed to authenticate to \\gigas\DTM_Projects.
    pause
    exit /b 1
)

REM 2. Set QGIS 3.32.1 as the OSGeo4W root and add its bin folder to PATH
set "OSGEO4W_ROOT=C:\Program Files\QGIS 3.32.1"
set "PATH=%OSGEO4W_ROOT%\bin;%PATH%"

REM 3. Run all QGIS/OSGeo4W startup scripts
for %%f in ("%OSGEO4W_ROOT%\etc\ini\*.bat") do call "%%f"

REM 4. Run the script that sits in the same folder as this .bat file,
REM    wherever that is (any user's Desktop, or a shared folder on C:\)
cd /d "%~dp0"
python "%~dp0archive_socet.py" %*

REM 5. Disconnect the network share so the next user doesn't inherit this session
net use "\\gigas\DTM_Projects" /delete /y >nul 2>&1

pause
