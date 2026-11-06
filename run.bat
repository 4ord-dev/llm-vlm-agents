@echo off
setlocal EnableExtensions
cd /d "%~dp0"

if /I "%~1"=="--mcp" (
    uv run python -m agent_project --mcp
    exit /b %ERRORLEVEL%
)

if not "%~1"=="" (
    uv run python -m agent_project %*
    exit /b %ERRORLEVEL%
)

uv run python -m agent_project
exit /b %ERRORLEVEL%
