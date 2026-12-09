@echo off
REM Robô de renomear guias — já configurado, é só abrir.
REM 1. Copie TODOS os arquivos desta pasta para dentro da sua pasta de documentos.
REM 2. Dê dois cliques neste iniciar.bat.
REM 3. Deixe esta janela aberta e jogue os PDFs na mesma pasta.
REM    O robô renomeia sozinho para REGISTRO-Primeiro-Ultimo.pdf
REM Para parar, feche esta janela.
REM
REM NOVO: este arquivo instala o Tesseract (OCR) sozinho na primeira
REM vez, se ele ainda não estiver no computador. Se o Windows pedir
REM permissão de administrador, clique em Sim. Se a rede bloquear
REM a instalação, o robô continua funcionando para PDFs com texto e
REM avisa na tela que o OCR não está disponível.
REM Se a pasta ficar numa rede (UNC), o CMD nao aceita cd nela.
REM pushd cria uma letra de unidade temporaria para a pasta da rede.
pushd "%~dp0"
if errorlevel 1 (
    echo ERRO: nao consegui entrar na pasta do robô: %~dp0
    echo Tente copiar esta pasta para a Area de Trabalho e rodar de la.
    pause
    exit /b 1
)
echo Ligando o robô de renomear guias...
echo Pasta vigiada: %CD%
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo ERRO: O Python nao foi encontrado.
    echo Instale o Python marcando "Add Python to PATH" (veja o README.md).
    echo.
    pause
    exit /b 1
)
python --version

echo Instalando/verificando as bibliotecas (só demora na primeira vez)...
python -m pip install --quiet --upgrade PyMuPDF pypdf pytesseract Pillow
if errorlevel 1 (
    echo Aviso: nao consegui instalar as bibliotecas. Verifique a internet e tente de novo.
    echo.
    pause
)

REM --- Tesseract (OCR): usa o que já existe, mesmo fora do PATH ---
if exist "%ProgramFiles%\Tesseract-OCR\tesseract.exe" set "PATH=%ProgramFiles%\Tesseract-OCR;%PATH%"
if exist "%ProgramFiles(x86)%\Tesseract-OCR\tesseract.exe" set "PATH=%ProgramFiles(x86)%\Tesseract-OCR;%PATH%"
where tesseract >nul 2>&1
if not errorlevel 1 goto :tesseract_ok

echo O Tesseract (OCR) ainda nao esta instalado. Baixando e instalando sozinho...
echo Isso demora uns 2 minutos na primeira vez. Se o Windows pedir permissao, clique em Sim.
echo.
set "TESS_SETUP=%TEMP%\tesseract-setup.exe"
powershell -NoProfile -Command "try { Invoke-WebRequest -Uri 'https://github.com/tesseract-ocr/tesseract/releases/download/5.5.3/tesseract-ocr-w64-setup-5.5.3.20260724.exe' -OutFile $env:TEMP\tesseract-setup.exe -UseBasicParsing; exit 0 } catch { exit 1 }"
if errorlevel 1 (
    echo Aviso: nao consegui baixar o instalador do Tesseract (sem internet ou download bloqueado).
    echo O robô vai ligar mesmo assim, mas só vai renomear PDFs com texto.
    echo As guias escaneadas (só imagem) vão para a pasta Revisar.
    echo.
    goto :sem_tesseract
)
"%TESS_SETUP%" /SILENT /SUPPRESSMSGBOXES /NORESTART
if exist "%ProgramFiles%\Tesseract-OCR\tesseract.exe" set "PATH=%ProgramFiles%\Tesseract-OCR;%PATH%"
where tesseract >nul 2>&1
if errorlevel 1 (
    if exist "%ProgramFiles%\Tesseract-OCR\tesseract.exe" (
        echo Tesseract instalado, mas nao entrou no PATH. O robô vai usar o caminho direto.
        echo.
    ) else (
        echo Aviso: a instalacao do Tesseract nao terminou (talvez precise de permissao de administrador).
        echo O robô vai ligar mesmo assim, mas só vai renomear PDFs com texto.
        echo.
        goto :sem_tesseract
    )
)
:tesseract_ok
echo OCR (Tesseract) pronto.
echo.
goto :iniciar

:sem_tesseract
echo OCR indisponível — PDFs com texto continuam sendo renomeados.
echo.

:iniciar
echo Iniciando o robô... nao feche esta janela.
echo.
python renomear_guias.py
echo.
echo O robô parou. Codigo de erro: %ERRORLEVEL%
echo Se parou sozinho, tira uma foto desta tela e me manda.
echo.
pause
