# -*- coding: utf-8 -*-
"""
Robô de renomear guias escaneadas — Windows
=============================================

Vigia uma pasta e renomeia automaticamente cada PDF novo de guia
hospitalar para:

    REGISTRO-Primeiro-Ultimo.pdf

Exemplo:  1234567-Maria-Teste.pdf   (o ".pdf" é do arquivo, não do nome)

De onde saem os dados (lidos de DENTRO do PDF):
- REGISTRO: o número de 7 dígitos que fica embaixo do código de barras,
  no canto superior direito da guia.
- Nome: o campo "Nome:" da seção "DADOS DO CONTRATANTE/PACIENTE"
  (a primeira ocorrência). Só o primeiro e o último nome vão para o
  nome do arquivo, sem espaços, separados por traço.

Como funciona:
1. O robô olha a pasta a cada 2 segundos (configurável).
2. Quando entra um PDF novo, espera ele terminar de ser gravado.
3. Primeiro tenta ler o texto que já existe dentro do PDF.
   Se o PDF for só imagem (escaneado), usa OCR (Tesseract).
4. Achou registro + nome -> renomeia o arquivo na mesma pasta.
   Se já existir um arquivo com esse nome, usa -2, -3... (nunca
   apaga nem sobrescreve nada).
5. Não conseguiu ler -> move o arquivo para a subpasta Revisar/
   e anota no log, sem apagar nada.

Uso:
    python renomear_guias.py                 (vigia sem parar)
    python renomear_guias.py --once          (renomeia o que já está
                                              na pasta e sai)
    python renomear_guias.py --folder "C:\\caminho\\Documentos-para-renomear"
    python renomear_guias.py --config config.json

Configuração: edite o arquivo config.json (mesma pasta do script).
Não é preciso editar este script para usar o robô.
"""

import argparse
import json
import logging
import os
import re
import shutil
import sys
import time
from pathlib import Path

# ---------------------------------------------------------------------------
# Configuração
# ---------------------------------------------------------------------------

SCRIPT_DIR = Path(__file__).resolve().parent

DEFAULT_CONFIG = {
    "watch_folder": ".",
    "revisar_folder_name": "Revisar",
    "log_file": "renomear_guias.log",
    "poll_interval_seconds": 2,
    "stable_checks": 2,
    # Número de registro: 7 dígitos sozinhos (não faz parte de um número maior,
    # como CPF de 11 dígitos ou telefone). É o número do código de barras.
    "registration_regex": r"(?<!\d)(\d{7})(?!\d)",
    # Campo do nome do paciente. A primeira ocorrência é a do paciente.
    "name_regex": r"Nome:\s*([A-Za-zÀ-ú' ]+)",
    "name_section_marker": "DADOS DO CONTRATANTE/PACIENTE",
    "ocr_languages": "por+eng",
    # Caminho do Tesseract no Windows. Vazio = deixa o programa procurar
    # sozinho. Exemplo: "C:/Program Files/Tesseract-OCR/tesseract.exe"
    "tesseract_cmd": "",
}

PARTICULAS = {"DE", "DA", "DO", "DOS", "DAS", "E"}
PALAVRAS_IGNORADAS_NO_NOME = {"REDE", "HOSPITAL", "S.A", "SA", "LTDA"}

# Nome de arquivo já no formato final: 1234567-Maria-Teste.pdf
JA_RENOMEADO = re.compile(r"^\d{7}-[A-Za-zÀ-ú]+-[A-Za-zÀ-ú]+\.pdf$", re.IGNORECASE)


def encontrar_tesseract(config):
    """Acha o executável do Tesseract, mesmo que ele não esteja no PATH.

    O instalador do Tesseract (UB-Mannheim) NÃO coloca o programa no PATH
    por padrão — foi por isso que o robô não achava o OCR mesmo depois
    de instalado. Procura, nesta ordem: o caminho do config.json, o PATH,
    uma pasta tesseract/ ao lado do robô e os locais padrão de instalação
    no Windows. Retorna o caminho como texto, ou None se não achar.
    """
    configurado = (config.get("tesseract_cmd") or "").strip()
    if configurado and Path(configurado).exists():
        return configurado
    no_path = shutil.which("tesseract")
    if no_path:
        return no_path
    candidatos = [
        SCRIPT_DIR / "tesseract" / "tesseract.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        / "Tesseract-OCR" / "tesseract.exe",
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
        / "Tesseract-OCR" / "tesseract.exe",
        Path.home() / "AppData" / "Local" / "Tesseract-OCR" / "tesseract.exe",
    ]
    for candidato in candidatos:
        try:
            if candidato.exists():
                return str(candidato)
        except OSError:
            continue
    return None


def load_config(config_path):
    """Lê config.json; se não existir ou estiver incompleto, usa o padrão."""
    config = dict(DEFAULT_CONFIG)
    if config_path and Path(config_path).exists():
        try:
            with open(config_path, encoding="utf-8") as f:
                config.update(json.load(f))
        except Exception as exc:  # noqa: BLE001 - config ruim não pode travar o robô
            print(f"AVISO: não consegui ler {config_path} ({exc}). Usando padrão.")
    return config


def setup_logging(log_path):
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[
            logging.FileHandler(log_path, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )
    return logging.getLogger("renomear_guias")


# ---------------------------------------------------------------------------
# Extração de texto do PDF (texto embutido primeiro, OCR depois)
# ---------------------------------------------------------------------------

def extract_text_embedded(pdf_path):
    """Tenta ler o texto que já existe dentro do PDF. Retorna '' se não houver."""
    # PyMuPDF é o mais rápido e fiel; pypdf é o plano B.
    try:
        import fitz  # PyMuPDF

        text_parts = []
        with fitz.open(pdf_path) as doc:
            for page in doc:
                text_parts.append(page.get_text())
        return "\n".join(text_parts)
    except Exception:
        pass
    try:
        from pypdf import PdfReader

        reader = PdfReader(str(pdf_path))
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    except Exception:
        return ""


def extract_text_ocr(pdf_path, config):
    """Lê o PDF como imagem (guia escaneada) usando OCR (Tesseract)."""
    try:
        import fitz  # PyMuPDF, para transformar cada página em imagem
        import pytesseract
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError(
            "OCR indisponível: faltam bibliotecas. "
            "Instale com: pip install PyMuPDF pytesseract Pillow "
            "e instale o Tesseract (veja o README)."
        ) from exc

    tesseract_cmd = encontrar_tesseract(config)
    if not tesseract_cmd:
        raise RuntimeError(
            "Tesseract não encontrado neste computador. "
            "Rode o iniciar.bat de novo — ele instala o Tesseract sozinho — "
            "ou instale em https://github.com/UB-Mannheim/tesseract/wiki"
        )
    pytesseract.pytesseract.tesseract_cmd = tesseract_cmd

    lang = config.get("ocr_languages", "por+eng")
    text_parts = []
    with fitz.open(pdf_path) as doc:
        for page in doc:
            pix = page.get_pixmap(dpi=300)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            text_parts.append(pytesseract.image_to_string(img, lang=lang))
    return "\n".join(text_parts)


def extract_text(pdf_path, config):
    """Texto embutido primeiro; se for pouco texto (PDF só-imagem), usa OCR."""
    text = extract_text_embedded(pdf_path)
    if len(text.strip()) >= 50:
        return text, "texto"
    try:
        ocr_text = extract_text_ocr(pdf_path, config)
        if len(ocr_text.strip()) > len(text.strip()):
            return ocr_text, "ocr"
    except Exception as exc:  # noqa: BLE001 - OCR é opcional, não pode travar
        logging.getLogger("renomear_guias").warning("OCR falhou em %s: %s", pdf_path.name, exc)
    return text, "texto"


# ---------------------------------------------------------------------------
# Registro + nome -> novo nome de arquivo
# ---------------------------------------------------------------------------

def titulo(palavra):
    """Maria, Silva, Teste — primeira letra maiúscula, resto minúscula."""
    return palavra[:1].upper() + palavra[1:].lower() if palavra else palavra


def extrair_registro(texto, config):
    """Número de 7 dígitos do código de barras (o da parte de cima da guia)."""
    padrao = re.compile(config.get("registration_regex", DEFAULT_CONFIG["registration_regex"]))
    encontrados = padrao.findall(texto)
    if not encontrados:
        return None
    # Se houver mais de um número de 7 dígitos, o do código de barras é o
    # que aparece primeiro (topo da primeira página).
    return encontrados[0]


def extrair_nome(texto, config):
    """Primeiro e último nome do campo 'Nome:' do paciente."""
    padrao = re.compile(
        config.get("name_regex", DEFAULT_CONFIG["name_regex"]), re.IGNORECASE
    )
    # Começa a procurar a partir da seção do paciente, se ela existir.
    marcador = config.get("name_section_marker") or ""
    inicio = texto.find(marcador) if marcador else -1
    trecho = texto[inicio:] if inicio >= 0 else texto

    for match in padrao.finditer(trecho):
        nome_completo = re.sub(r"\s+", " ", match.group(1)).strip()
        # Corta o que vier depois do nome na mesma linha (ex.: "Data de Nascimento:")
        nome_completo = re.split(r"\s{2,}|Data de|Telefone|CPF", nome_completo)[0].strip()
        palavras = [p for p in nome_completo.split() if p]
        if not palavras:
            continue
        # Pula o nome do hospital/contratado, que também tem campo "Nome:".
        if palavras[0].upper() in PALAVRAS_IGNORADAS_NO_NOME:
            continue
        primeiro = titulo(palavras[0])
        # Último sobrenome: última palavra que não seja partícula (de, da...).
        sobrenomes = [p for p in palavras[1:] if p.upper() not in PARTICULAS]
        if not sobrenomes:
            continue
        ultimo = titulo(sobrenomes[-1])
        return primeiro, ultimo
    return None


def novo_nome_arquivo(texto, config):
    """Retorna 'REGISTRO-Primeiro-Ultimo.pdf' ou None se faltar algum dado."""
    registro = extrair_registro(texto, config)
    nome = extrair_nome(texto, config)
    if not registro or not nome:
        return None, registro, nome
    primeiro, ultimo = nome
    nome_arquivo = f"{registro}-{primeiro}-{ultimo}.pdf"
    # Segurança: tira qualquer caractere proibido no Windows.
    nome_arquivo = re.sub(r'[<>:"/\\|?*]', "-", nome_arquivo)
    return nome_arquivo, registro, nome


# ---------------------------------------------------------------------------
# Arquivo pronto? Renomear / mover para Revisar
# ---------------------------------------------------------------------------

def arquivo_estavel(caminho, config):
    """True se o tamanho do arquivo não mudou (terminou de ser gravado)."""
    checks = max(1, int(config.get("stable_checks", 2)))
    try:
        tamanho_anterior = caminho.stat().st_size
    except OSError:
        return False
    for _ in range(checks):
        time.sleep(1)
        try:
            tamanho = caminho.stat().st_size
        except OSError:
            return False
        if tamanho != tamanho_anterior:
            return False
        tamanho_anterior = tamanho
    return True


def nome_sem_colisao(pasta, nome_desejado):
    """Se o nome já existir, usa -2, -3... Nunca sobrescreve."""
    candidato = pasta / nome_desejado
    if not candidato.exists():
        return candidato
    base = candidato.stem
    for i in range(2, 100):
        candidato = pasta / f"{base}-{i}.pdf"
        if not candidato.exists():
            return candidato
    raise RuntimeError(f"Não consegui um nome livre para {nome_desejado} em {pasta}")


def processar_arquivo(pdf_path, pasta_vigiada, pasta_revisar, config, log):
    """Processa um PDF. Retorna True se renomeou, False se foi para Revisar."""
    if JA_RENOMEADO.match(pdf_path.name):
        return True  # já está no formato final, não mexe

    if not arquivo_estavel(pdf_path, config):
        log.info("Aguardando terminar de gravar: %s", pdf_path.name)
        return False

    try:
        texto, origem = extract_text(pdf_path, config)
    except Exception as exc:  # noqa: BLE001
        log.error("Não consegui ler %s: %s", pdf_path.name, exc)
        texto, origem = "", "erro"

    novo_nome, registro, nome = novo_nome_arquivo(texto, config)
    if not novo_nome:
        destino = nome_sem_colisao(pasta_revisar, pdf_path.name)
        try:
            shutil.move(str(pdf_path), str(destino))
        except Exception as exc:  # noqa: BLE001
            log.error("Não consegui mover %s para Revisar: %s", pdf_path.name, exc)
            return False
        log.warning(
            "REVISAR: %s -> %s (registro=%s nome=%s, origem=%s)",
            pdf_path.name, destino.name, registro, nome, origem,
        )
        return False

    destino = nome_sem_colisao(pasta_vigiada, novo_nome)
    try:
        pdf_path.rename(destino)
    except Exception as exc:  # noqa: BLE001
        log.error("Não consegui renomear %s: %s", pdf_path.name, exc)
        return False
    log.info("RENOMEADO: %s -> %s (origem=%s)", pdf_path.name, destino.name, origem)
    return True


def processar_pasta_uma_vez(pasta_vigiada, pasta_revisar, config, log):
    """Renomeia todos os PDFs que estão na pasta agora. Retorna (ok, revisar)."""
    ok = revisar = 0
    for pdf_path in sorted(pasta_vigiada.glob("*.pdf")):
        if pdf_path.parent != pasta_vigiada:
            continue
        if processar_arquivo(pdf_path, pasta_vigiada, pasta_revisar, config, log):
            ok += 1
        else:
            revisar += 1
    return ok, revisar


# ---------------------------------------------------------------------------
# Vigia contínua
# ---------------------------------------------------------------------------

def vigiar(pasta_vigiada, pasta_revisar, config, log):
    log.info("Vigiando a pasta: %s", pasta_vigiada)
    log.info("Arquivos que não derem para ler vão para: %s", pasta_revisar)
    log.info("Para parar, feche esta janela (Ctrl+C).")
    ja_vistos = set()
    while True:
        try:
            for pdf_path in sorted(pasta_vigiada.glob("*.pdf")):
                if pdf_path.name in ja_vistos:
                    continue
                if JA_RENOMEADO.match(pdf_path.name):
                    ja_vistos.add(pdf_path.name)
                    continue
                processar_arquivo(pdf_path, pasta_vigiada, pasta_revisar, config, log)
                # Só marca como visto se o arquivo saiu da pasta (foi renomeado
                # ou movido para Revisar). Se ele continua lá com o nome
                # original — ex.: ainda estava sendo gravado — tenta de novo
                # no próximo ciclo.
                if not pdf_path.exists():
                    ja_vistos.add(pdf_path.name)
            time.sleep(float(config.get("poll_interval_seconds", 2)))
        except KeyboardInterrupt:
            log.info("Robô parado pelo usuário. Até mais!")
            break


def resolver_pasta(valor_config, argumento_cli):
    """Pasta da linha de comando vence; senão, a do config.json (relativa ao script)."""
    if argumento_cli:
        return Path(argumento_cli).expanduser()
    caminho = Path(valor_config).expanduser()
    if not caminho.is_absolute():
        caminho = SCRIPT_DIR / caminho
    return caminho


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Renomeia guias escaneadas para REGISTRO-Primeiro-Ultimo.pdf"
    )
    parser.add_argument("--config", default=str(SCRIPT_DIR / "config.json"),
                        help="Caminho do config.json")
    parser.add_argument("--folder", default=None,
                        help="Pasta vigiada (vence o config.json)")
    parser.add_argument("--once", action="store_true",
                        help="Renomeia o que já está na pasta e sai")
    args = parser.parse_args(argv)

    config = load_config(args.config)
    pasta_vigiada = resolver_pasta(config.get("watch_folder"), args.folder)
    pasta_vigiada.mkdir(parents=True, exist_ok=True)
    pasta_revisar = pasta_vigiada / config.get("revisar_folder_name", "Revisar")
    pasta_revisar.mkdir(parents=True, exist_ok=True)

    log_path = Path(config.get("log_file", "renomear_guias.log"))
    if not log_path.is_absolute():
        log_path = SCRIPT_DIR / log_path
    log = setup_logging(log_path)

    log.info("=== Robô de renomear guias iniciado ===")
    log.info("Pasta vigiada: %s", pasta_vigiada)
    caminho_tesseract = encontrar_tesseract(config)
    if caminho_tesseract:
        log.info("OCR (Tesseract) encontrado em: %s", caminho_tesseract)
    else:
        log.warning(
            "OCR (Tesseract) NÃO ENCONTRADO: guias escaneadas (só imagem) vão "
            "para Revisar; PDFs com texto continuam sendo renomeados. "
            "Rode o iniciar.bat para instalar o Tesseract automaticamente."
        )

    if args.once:
        ok, revisar = processar_pasta_uma_vez(pasta_vigiada, pasta_revisar, config, log)
        log.info("Fim: %d renomeado(s), %d para revisar.", ok, revisar)
        print(f"\nPronto: {ok} renomeado(s), {revisar} para revisar (pasta Revisar/).")
        return 0

    vigiar(pasta_vigiada, pasta_revisar, config, log)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
