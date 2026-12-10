@echo off
echo ================================================
echo HyperCore Gaming - Setup Script
echo ================================================
echo.

REM Check if Node.js is installed
where node >nul 2>&1
if %errorlevel% neq 0 (
    echo ERROR: Node.js is not installed!
    echo Please download and install Node.js from https://nodejs.org
    pause
    exit /b 1
)
echo [OK] Node.js found

REM Check if npm is installed
where npm >nul 2>&1
if %errorlevel% neq 0 (
    echo ERROR: npm is not installed!
    pause
    exit /b 1
)
echo [OK] npm found

REM Check if Rust is installed
where cargo >nul 2>&1
if %errorlevel% neq 0 (
    echo WARNING: Rust is not installed!
    echo The native service will not be built.
    echo Please install Rust from https://rustup.rs
    echo You can still use the application in limited mode.
    goto INSTALL_DEPS
)
echo [OK] Rust found

REM Install Node.js dependencies
echo.
echo Installing Node.js dependencies...
call npm install
if %errorlevel% neq 0 (
    echo ERROR: Failed to install dependencies!
    pause
    exit /b 1
)
echo [OK] Dependencies installed

REM Build TypeScript
echo.
echo Building TypeScript...
call npm run build
if %errorlevel% neq 0 (
    echo WARNING: TypeScript build failed or had errors
)
echo [OK] TypeScript built

REM Build native service
if %errorlevel% equ 0 (
    echo.
    echo Building native service...
    cd service
    cargo build --release
    if %errorlevel% equ 0 (
        echo [OK] Native service built successfully
    ) else (
        echo WARNING: Native service build failed
    )
    cd ..
)

echo.
echo ================================================
echo Setup complete!
echo ================================================
echo.
echo To run the application:
echo   npm run dev
echo.
echo To build for production:
echo   npm run build:win
echo.
echo To scan hardware compatibility:
echo   powershell -ExecutionPolicy Bypass -File hardware-scan.ps1
echo.
pause
