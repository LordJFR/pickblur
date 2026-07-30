@echo off
REM build_exe.bat
REM
REM Builds a standalone Windows .exe for pickblur's graphical launcher.
REM
REM RUN THIS ON WINDOWS, from inside your pickblur-env conda environment
REM (or any venv where `pip install -e .` has already succeeded), from
REM this "launcher" folder.
REM
REM Usage:
REM     conda activate pickblur-env
REM     cd path\to\pickblur\launcher
REM     build_exe.bat

echo Installing PyInstaller...
python -m pip install --upgrade pyinstaller
if errorlevel 1 (
    echo Failed to install PyInstaller. Check your internet connection / environment.
    exit /b 1
)

echo.
echo Building pickblur.exe ...
python -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onefile ^
    --windowed ^
    --name pickblur ^
    --collect-all cv2 ^
    --collect-all pickblur ^
    --collect-data pickblur.data ^
    pickblur_launcher.py

if errorlevel 1 (
    echo Build failed. See the output above for details.
    exit /b 1
)

echo.
echo Done. Your executable is at: dist\pickblur.exe
echo You can copy that single file anywhere on your Windows machine and run it directly.
pause
