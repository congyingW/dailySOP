@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ============================================
echo  Daily SOP 便携版打包
echo ============================================
if not exist ".venv\Scripts\python.exe" (
    echo [1/5] 创建虚拟环境 .venv
    python -m venv .venv || goto :fail
) else (
    echo [1/5] 已有虚拟环境 .venv
)

echo [2/5] 安装/更新依赖
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q PySide6 openpyxl pyinstaller || goto :fail

echo [3/5] 生成图标
if not exist "resources\app.ico" (
    ".venv\Scripts\python.exe" packaging\make_icon.py || goto :fail
)

echo [4/5] 打包（PyInstaller onedir）
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --distpath dist --workpath build packaging\DailySOP.spec || goto :fail

echo [5/5] 写入便携标记
>"dist\DailySOP\portable.txt" echo 便携模式标记：此文件存在时，数据保存在本目录 data\ 下。删除可切换为标准模式（%%LOCALAPPDATA%%\DailySOP）。
if exist "README_便携版.txt" copy /y "README_便携版.txt" "dist\DailySOP\README_便携版.txt" >nul

echo.
echo 打包完成： %~dp0dist\DailySOP\DailySOP.exe
echo 整个 dist\DailySOP 文件夹可拷贝到 U 盘，双击 DailySOP.exe 即可使用。
pause
exit /b 0

:fail
echo.
echo 打包失败，请检查上面的错误信息。
pause
exit /b 1
