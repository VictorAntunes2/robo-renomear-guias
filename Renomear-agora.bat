@echo off
REM Renomeia agora tudo que já está nesta pasta e fecha.
REM Use este arquivo para testar, sem deixar o robô vigiando.
REM pushd em vez de cd: a pasta pode ficar numa rede (UNC).
pushd "%~dp0"
if errorlevel 1 (
    echo ERRO: nao consegui entrar na pasta do robô: %~dp0
    pause
    exit /b 1
)
if exist "%ProgramFiles%\Tesseract-OCR\tesseract.exe" set "PATH=%ProgramFiles%\Tesseract-OCR;%PATH%"
if exist "%ProgramFiles(x86)%\Tesseract-OCR\tesseract.exe" set "PATH=%ProgramFiles(x86)%\Tesseract-OCR;%PATH%"
python -m pip install --quiet PyMuPDF pypdf pytesseract Pillow
python renomear_guias.py --once
echo.
pause
