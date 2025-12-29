@echo off
cd /d %~dp0

echo ========================================================
echo  [1] Robot Start (Memory Mode)
echo ========================================================
python main.py

echo.
echo ========================================================
echo  [2] Creating Excel File
echo ========================================================
python export_excel.py

echo.
echo ========================================================
echo  [3] Opening Excel
echo ========================================================
if exist "C:\akiya\空き家リスト_最新.xlsx" (
    start "" "C:\akiya\空き家リスト_最新.xlsx"
) else (
    echo No Excel file found.
)
pause
