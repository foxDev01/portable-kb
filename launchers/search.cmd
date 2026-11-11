@echo off
chcp 65001 >nul
call "%~dp0_env.cmd"

if not "%~1"=="" goto have_query
set /p "Q=Query: "
"%PY%" "%AI_ROOT%\kb.py" search "%Q%"
goto done

:have_query
"%PY%" "%AI_ROOT%\kb.py" search %*

:done
echo.
pause
