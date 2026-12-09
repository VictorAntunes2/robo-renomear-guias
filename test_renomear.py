# -*- coding: utf-8 -*-
"""Teste do robô de renomear guias — só com dados FICTÍCIOS.

Cria PDFs sintéticos com o mesmo layout da guia (Nome:, número do
código de barras, Convênio: PARTICULAR) e verifica se o extrator
produz o nome correto. Não usa nenhum dado real de paciente.

Rodar:  python test_renomear.py
"""

import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import renomear_guias as rg  # noqa: E402

# Dados 100% fictícios, só para teste.
PACIENTE_TESTE = "MARIA DA SILVA TESTE"
REGISTRO_TESTE = "1234567"
NOME_ESPERADO = "1234567-Maria-Teste.pdf"


def criar_pdf_com_texto(caminho):
    """PDF com texto embutido, imitando o layout da guia."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(caminho), pagesize=A4)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(60, 800, "HOSPITAL EXEMPLO")
    c.setFont("Helvetica", 11)
    c.drawString(220, 780, "TERMO DE PRESTACAO DE SERVICOS DE ASSISTENCIA")
    c.drawString(260, 765, "MEDICA HOSPITALAR")
    # Número do código de barras, canto superior direito.
    c.setFont("Helvetica", 11)
    c.drawString(480, 800, REGISTRO_TESTE)
    c.drawString(480, 785, "||||||||||||||||||")
    c.setFont("Helvetica-Bold", 12)
    c.drawString(200, 730, "DADOS DO CONTRATANTE/PACIENTE")
    c.setFont("Helvetica", 11)
    c.drawString(60, 705, f"Nome: {PACIENTE_TESTE}")
    c.drawString(350, 665, "Convenio: PARTICULAR")
    c.drawString(60, 645, "Convenio: EXEMPLO")
    c.setFont("Helvetica-Bold", 12)
    c.drawString(200, 610, "DADOS DO CONTRATANTE/RESPONSAVEL")
    c.setFont("Helvetica", 11)
    c.drawString(60, 585, f"Nome: {PACIENTE_TESTE}")
    c.setFont("Helvetica-Bold", 12)
    c.drawString(200, 550, "DADOS DO CONTRATADO/HOSPITAL")
    c.setFont("Helvetica", 11)
    c.drawString(60, 525, "Nome: HOSPITAL EXEMPLO S.A.")
    c.showPage()
    c.save()


def criar_pdf_so_imagem(caminho):
    """PDF só-imagem (como um escaneado): o texto vira desenho, sem camada de texto."""
    from PIL import Image, ImageDraw, ImageFont
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    img = Image.new("RGB", (1200, 1600), "white")
    d = ImageDraw.Draw(img)
    try:
        fonte = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 28)
        fonte_b = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 32)
    except OSError:
        fonte = fonte_b = ImageFont.load_default()
    d.text((60, 60), "HOSPITAL EXEMPLO", fill="black", font=fonte_b)
    d.text((700, 60), REGISTRO_TESTE, fill="black", font=fonte)
    d.text((200, 200), "DADOS DO CONTRATANTE/PACIENTE", fill="black", font=fonte_b)
    d.text((60, 260), f"Nome: {PACIENTE_TESTE}", fill="black", font=fonte)
    d.text((60, 320), "Convenio: PARTICULAR", fill="black", font=fonte)
    tmp_img = caminho.with_suffix(".png")
    img.save(tmp_img)
    c = canvas.Canvas(str(caminho), pagesize=A4)
    c.drawImage(ImageReader(str(tmp_img)), 0, 0, width=A4[0], height=A4[1])
    c.showPage()
    c.save()
    tmp_img.unlink(missing_ok=True)


def main():
    config = dict(rg.DEFAULT_CONFIG)
    base = Path(tempfile.mkdtemp(prefix="teste_guias_"))
    print(f"Pasta de teste: {base}")
    resultados = []

    # --- Teste 1: PDF com texto embutido -------------------------------
    pdf_texto = base / "20260101_120000.pdf"
    criar_pdf_com_texto(pdf_texto)
    texto, origem = rg.extract_text(pdf_texto, config)
    novo, registro, nome = rg.novo_nome_arquivo(texto, config)
    ok1 = novo == NOME_ESPERADO
    resultados.append(("1. PDF com texto -> nome correto", ok1, novo))
    print(f"[{'OK' if ok1 else 'FALHOU'}] Teste 1 (origem={origem}): {novo}  esperado: {NOME_ESPERADO}")

    # --- Teste 2: PDF só-imagem (OCR) ----------------------------------
    pdf_img = base / "20260101_120100.pdf"
    criar_pdf_so_imagem(pdf_img)
    try:
        texto2, origem2 = rg.extract_text(pdf_img, config)
        novo2, _, _ = rg.novo_nome_arquivo(texto2, config)
        ok2 = novo2 == NOME_ESPERADO
        resultados.append(("2. PDF só-imagem (OCR) -> nome correto", ok2, novo2))
        print(f"[{'OK' if ok2 else 'FALHOU'}] Teste 2 (origem={origem2}): {novo2}  esperado: {NOME_ESPERADO}")
    except Exception as exc:  # noqa: BLE001
        resultados.append(("2. PDF só-imagem (OCR) -> nome correto", False, str(exc)))
        print(f"[FALHOU] Teste 2 (OCR indisponível neste computador): {exc}")

    # --- Teste 3: --once renomeia na pasta e não sobrescreve -----------
    pasta = base / "Documentos-para-renomear"
    pasta.mkdir()
    (pasta / "Revisar").mkdir()
    shutil.copy(pdf_texto, pasta / "20260101_120000.pdf")
    shutil.copy(pdf_texto, pasta / "20260101_120200.pdf")  # mesmo paciente -> -2
    # Arquivo ilegível: PDF vazio de texto e sem OCR legível.
    (pasta / "20260101_120300.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")
    log = rg.setup_logging(base / "teste.log")
    ok_n, rev_n = rg.processar_pasta_uma_vez(pasta, pasta / "Revisar", config, log)
    nomes = sorted(p.name for p in pasta.glob("*.pdf"))
    revisar = sorted(p.name for p in (pasta / "Revisar").glob("*.pdf"))
    ok3 = nomes == ["1234567-Maria-Teste-2.pdf", "1234567-Maria-Teste.pdf"]
    ok4 = revisar == ["20260101_120300.pdf"]
    resultados.append(("3. --once renomeia e usa -2 sem sobrescrever", ok3, nomes))
    resultados.append(("4. Ilegível vai para Revisar, sem apagar", ok4, revisar))
    print(f"[{'OK' if ok3 else 'FALHOU'}] Teste 3: arquivos na pasta: {nomes}")
    print(f"[{'OK' if ok4 else 'FALHOU'}] Teste 4: arquivos em Revisar: {revisar}")

    print()
    total_ok = sum(1 for _, ok, _ in resultados if ok)
    print(f"Resultado: {total_ok}/{len(resultados)} testes passaram.")
    for nome_teste, ok, detalhe in resultados:
        print(f"  {'OK' if ok else 'FALHOU'} - {nome_teste}: {detalhe}")
    print(f"\nArquivos de teste ficaram em: {base} (pode apagar depois)")
    return 0 if total_ok == len(resultados) else 1


if __name__ == "__main__":
    raise SystemExit(main())
