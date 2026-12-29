@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在打包单文件无依赖 EXE（首次约需 1-2 分钟）...
pyinstaller --noconfirm --clean --onefile --windowed --uac-admin ^
  --name "星穹遗器自动筛选锁工具_v4.8" ^
  --add-data "plans.json;." ^
  --collect-all rapidocr_onnxruntime ^
  --collect-all onnxruntime ^
  --exclude-module matplotlib ^
  --exclude-module scipy ^
  --exclude-module pandas ^
  --exclude-module torch ^
  --exclude-module IPython ^
  --exclude-module pytest ^
  app_gui.py
echo.
echo 打包完成！输出位于 dist\星穹遗器自动筛选锁工具_v4.8.exe
pause
