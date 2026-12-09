# -*- coding: utf-8 -*-
"""
Robô de renomear guias — versão com janela (sem CMD)
=====================================================
Dê dois cliques em Abrir-robo.vbs (ou em renomear_guias_gui.pyw).
Abre uma janela com botões, sem tela preta:
  - Renomear agora: renomeia todos os PDFs da pasta e mostra o resultado.
  - Vigiar: fica vigiando a pasta e renomeia cada PDF novo que entrar.
  - Instalar Tesseract: baixa e instala o OCR sozinho (1ª vez).
A pasta padrão é a pasta onde está este arquivo. Use "Escolher pasta"
para apontar para outra pasta, ex.: a pasta de documentos.
"""
import logging
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import renomear_guias as robo  # noqa: E402


class GuiLogHandler(logging.Handler):
    def __init__(self, q):
        super().__init__()
        self.q = q

    def emit(self, record):
        try:
            self.q.put(self.format(record))
        except Exception:
            pass


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Robô de renomear guias")
        self.geometry("640x520")
        self.config = robo.load_config(str(SCRIPT_DIR / "config.json"))
        self.pasta = robo.resolver_pasta(self.config.get("watch_folder"), None)
        self.vigiando = False
        self.thread_vigia = None
        self.fila_log = queue.Queue()

        # --- pasta ---
        frm = ttk.Frame(self, padding=10)
        frm.pack(fill="x")
        ttk.Label(frm, text="Pasta das guias:").pack(anchor="w")
        self.var_pasta = tk.StringVar(value=str(self.pasta))
        ttk.Entry(frm, textvariable=self.var_pasta, width=70).pack(fill="x", pady=4)
        ttk.Button(frm, text="Escolher pasta...", command=self.escolher_pasta).pack(anchor="w")

        # --- status Tesseract ---
        self.var_ocr = tk.StringVar(value="Verificando OCR...")
        ttk.Label(frm, textvariable=self.var_ocr).pack(anchor="w", pady=4)
        self.atualizar_status_ocr()

        # --- botões ---
        btns = ttk.Frame(self, padding=10)
        btns.pack(fill="x")
        self.btn_renomear = ttk.Button(btns, text="Renomear agora", command=self.renomear_agora)
        self.btn_renomear.pack(side="left", padx=4)
        self.btn_vigiar = ttk.Button(btns, text="Começar a vigiar", command=self.alternar_vigia)
        self.btn_vigiar.pack(side="left", padx=4)
        ttk.Button(btns, text="Instalar Tesseract", command=self.instalar_tesseract).pack(side="left", padx=4)

        # --- log ---
        ttk.Label(self, text="Resultado:").pack(anchor="w", padx=10)
        self.log_area = scrolledtext.ScrolledText(self, height=18, wrap="word")
        self.log_area.pack(fill="both", expand=True, padx=10, pady=5)
        self.log("Robô pronto. Escolha a pasta e clique em 'Renomear agora'.")
        self.log(f"Pasta atual: {self.pasta}")
        if not robo.encontrar_tesseract(self.config):
            self.log("AVISO: Tesseract (OCR) ainda não instalado. Guias escaneadas vão para Revisar até instalar. Clique em 'Instalar Tesseract'.")
        self.after(200, self.drenar_fila_log)

    def log(self, texto):
        self.log_area.insert("end", texto + "\n")
        self.log_area.see("end")
        self.update_idletasks()

    def drenar_fila_log(self):
        while True:
            try:
                linha = self.fila_log.get_nowait()
            except queue.Empty:
                break
            self.log(linha)
        self.after(200, self.drenar_fila_log)

    def atualizar_status_ocr(self):
        caminho = robo.encontrar_tesseract(self.config)
        if caminho:
            self.var_ocr.set(f"OCR (Tesseract) pronto: {caminho}")
        else:
            self.var_ocr.set("OCR (Tesseract) NÃO instalado — clique em 'Instalar Tesseract'.")

    def escolher_pasta(self):
        escolhida = filedialog.askdirectory(initialdir=str(self.pasta))
        if escolhida:
            self.pasta = Path(escolhida)
            self.var_pasta.set(str(self.pasta))

    def _preparar(self):
        pasta = Path(self.var_pasta.get()).expanduser()
        pasta.mkdir(parents=True, exist_ok=True)
        revisar = pasta / self.config.get("revisar_folder_name", "Revisar")
        revisar.mkdir(parents=True, exist_ok=True)
        log = logging.getLogger("renomear_guias")
        log.setLevel(logging.INFO)
        handler = GuiLogHandler(self.fila_log)
        handler.setFormatter(logging.Formatter("%(asctime)s | %(message)s", "%H:%M:%S"))
        # Evita duplicar handlers a cada clique.
        log.handlers = [h for h in log.handlers if not isinstance(h, GuiLogHandler)]
        log.addHandler(handler)
        log.propagate = False
        return pasta, revisar, log

    def renomear_agora(self):
        pasta, revisar, log = self._preparar()
        self.log(f"Renomeando PDFs em: {pasta}")
        self.btn_renomear.config(state="disabled")
        def trabalho():
            try:
                ok, revisar_n = robo.processar_pasta_uma_vez(pasta, revisar, self.config, log)
                self.fila_log.put(f"Pronto: {ok} renomeado(s), {revisar_n} para revisar (pasta Revisar/).")
            except Exception as exc:  # noqa: BLE001
                self.fila_log.put(f"ERRO: {exc}")
            finally:
                self.after(0, lambda: self.btn_renomear.config(state="normal"))
        threading.Thread(target=trabalho, daemon=True).start()

    def alternar_vigia(self):
        if self.vigiando:
            self.vigiando = False
            self.btn_vigiar.config(text="Começar a vigiar")
            self.log("Vigia parada. Feche a janela quando quiser.")
            return
        pasta, revisar, log = self._preparar()
        self.vigiando = True
        self.btn_vigiar.config(text="Parar de vigiar")
        self.log(f"Vigiando: {pasta} — deixe esta janela aberta.")
        def trabalho():
            vistos = set()
            while self.vigiando:
                try:
                    for pdf in sorted(pasta.glob("*.pdf")):
                        if not self.vigiando:
                            break
                        if pdf.name in vistos or robo.JA_RENOMEADO.match(pdf.name):
                            vistos.add(pdf.name)
                            continue
                        robo.processar_arquivo(pdf, pasta, revisar, self.config, log)
                        if not pdf.exists():
                            vistos.add(pdf.name)
                except Exception as exc:  # noqa: BLE001
                    self.fila_log.put(f"ERRO na vigia: {exc}")
                time.sleep(float(self.config.get("poll_interval_seconds", 2)))
        self.thread_vigia = threading.Thread(target=trabalho, daemon=True)
        self.thread_vigia.start()

    def instalar_tesseract(self):
        self.log("Baixando e instalando o Tesseract... demora uns 2 minutos. Não feche a janela.")
        def trabalho():
            try:
                setup = Path(os.environ.get("TEMP", str(SCRIPT_DIR))) / "tesseract-setup.exe"
                import urllib.request
                url = "https://github.com/tesseract-ocr/tesseract/releases/download/5.5.3/tesseract-ocr-w64-setup-5.5.3.20260724.exe"
                urllib.request.urlretrieve(url, str(setup))
                self.fila_log.put("Download pronto. Instalando...")
                subprocess.run([str(setup), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], check=False)
                self.after(0, self.atualizar_status_ocr)
                caminho = robo.encontrar_tesseract(self.config)
                if caminho:
                    self.fila_log.put(f"Tesseract instalado: {caminho}")
                else:
                    self.fila_log.put("Instalação terminou, mas o Tesseract não foi encontrado. Pode precisar de permissão de administrador — tente de novo clicando com o botão direito em Abrir-robo.vbs > Executar como administrador.")
            except Exception as exc:  # noqa: BLE001
                self.fila_log.put(f"Não consegui baixar/instalar o Tesseract: {exc}. O download pode estar bloqueado pela rede.")
        threading.Thread(target=trabalho, daemon=True).start()


if __name__ == "__main__":
    try:
        app = App()
        app.mainloop()
    except Exception as exc:  # noqa: BLE001
        messagebox.showerror("Robô de renomear guias", f"Não consegui abrir a janela:\n{exc}")
