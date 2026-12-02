@echo off
chcp 65001 >nul
setlocal

for %%I in ("%~dp0.") do set "PROJECT_ROOT=%%~fI"
set "PYTHONPATH=%PROJECT_ROOT%\src"
set "PYTHONUTF8=1"
set "PYTHON_EXE=C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"

if not exist "%PYTHON_EXE%" (
    where python >nul 2>nul
    if errorlevel 1 (
        echo [ERROR] Python was not found.
        echo Open this project in Codex and check the runtime first.
        pause
        exit /b 1
    )
    set "PYTHON_EXE=python"
)

if not "%~1"=="" (
    set "BATCH_DATE=%~1"
) else (
    echo Mexico Product Imaging - Manual Start
    echo.
    set /p "BATCH_DATE=Enter the batch folder date, for example 2026-11-8: "
)

if "%BATCH_DATE%"=="" (
    echo [ERROR] No batch date was entered.
    pause
    exit /b 1
)

if /I "%~2"=="plan" (
    set "RUN_MODE=plan"
) else if /I "%~2"=="full" (
    set "RUN_MODE=full"
) else (
    set "RUN_MODE=full"
    echo [MODE] Full mode selected by default. Use the second argument "plan" only when planning is requested.
)

cd /d "%PROJECT_ROOT%"

echo.
echo Processing batch: %BATCH_DATE%
echo.

"%PYTHON_EXE%" -m mexico_product_imaging run --project-root "%PROJECT_ROOT%" --date "%BATCH_DATE%"

if errorlevel 1 (
    echo.
    echo [FAILED] The batch did not complete. Review the error above.
    pause
    exit /b 1
)

echo.
echo [DONE] Excel reading, SKU matching, rules, and the image plan are complete.
echo.
if /I "%RUN_MODE%"=="plan" (
    echo [STATUS] Planning finished. The batch remains in progress or blocked until generation and review.
    pause
    exit /b 0
)

echo Preparing Codex built-in image generation jobs...
echo.

"%PYTHON_EXE%" -m mexico_product_imaging prepare-codex-jobs --project-root "%PROJECT_ROOT%" --date "%BATCH_DATE%"

if errorlevel 1 (
    echo.
    echo [FAILED] Codex image job preparation did not complete.
    echo Fix the error above and run this BAT again.
    pause
    exit /b 1
)

echo.
echo [DONE] Codex built-in image job manifest was created.
echo [NEXT] When launched from Codex, the current chat should now execute the prepared image jobs automatically.
echo [STATUS] Check the ready and blocked counts above. No API key is required.
echo [STATUS] Eligible images are not generated until Codex executes the jobs.
echo.
pause
endlocal
