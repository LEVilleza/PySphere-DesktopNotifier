@echo off
setlocal
echo Building DesktopNotifierV2 Windows executable with PyInstaller...
pyinstaller --noconsole --onefile --name DesktopNotifierV2 main.py
echo.
echo Build complete. Check the "dist" folder for DesktopNotifierV2.exe.
endlocal

