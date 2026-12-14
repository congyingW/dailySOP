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
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q PySide6 pyinstaller || goto :fail

echo [3/5] 生成图标
if not exist "resources\app.ico" (
    ".venv\Scripts\python.exe" packaging\make_icon.py || goto :fail
)

echo [4/5] 打包（PyInstaller onefile：单文件 exe）
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --distpath dist --workpath build packaging\DailySOP.spec || goto :fail

echo [5/5] 写入便携标记
>"dist\portable.txt" echo 便携模式标记：此文件存在时，数据保存在本目录 data\ 下。删除可切换为标准模式（%%LOCALAPPDATA%%\DailySOP）。
if exist "README_便携版.txt" copy /y "README_便携版.txt" "dist\README_便携版.txt" >nul

echo.
echo 打包完成： %~dp0dist\DailySOP.exe
echo 把 dist 下的 DailySOP.exe、portable.txt 和 README_便携版.txt 三个文件拷走即可使用，
echo 双击 exe 即可运行（首次启动会解压到临时目录，稍慢 1~3 秒）。
pause
exit /b 0

:fail
echo.
echo 打包失败，请检查上面的错误信息。
pause
exit /b 1
