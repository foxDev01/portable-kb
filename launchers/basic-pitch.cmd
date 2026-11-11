@echo off
chcp 65001 >nul
call "%~dp0_env.cmd"

if "%~1"=="" goto usage

set "OUT=%AI_ROOT%\data\Notes"
if not exist "%OUT%" mkdir "%OUT%"

echo Basic Pitch (audio -^> MIDI/notes, ONNX)
echo Output: %OUT%
echo.
"%PY%" -m basic_pitch.predict --model-serialization onnx "%OUT%" %*
set "RC=%ERRORLEVEL%"
echo.
if not "%RC%"=="0" echo [!] basic-pitch exited with code %RC%
echo Results saved to: %OUT%
echo.
pause
exit /b %RC%

:usage
echo Usage: basic-pitch.cmd ^<audio_file^> [more_audio_files...]
echo.
echo Extracts notes from audio and writes MIDI files to:
echo   %AI_ROOT%\data\Notes
echo.
echo Example:
echo   basic-pitch.cmd "C:\path\to\song.wav"
echo.
echo You can also drag and drop an audio file onto this .cmd.
echo.
pause
exit /b 1
