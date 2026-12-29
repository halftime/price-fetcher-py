@echo off
setlocal
pushd "%~dp0"
python run_fetchers.py %*
set "fetchExitCode=%ERRORLEVEL%"
popd
exit /b %fetchExitCode%
pause