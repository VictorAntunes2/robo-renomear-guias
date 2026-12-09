# Robô de renomear PDFs escaneados

Renomeia PDFs escaneados de documentos (por exemplo, guias) para
`REGISTRO-Primeiro-Ultimo.pdf`, lendo o registro e o nome de dentro
do próprio PDF — sem renomear arquivo por arquivo na mão.

Exemplo: `20260101_120000.pdf` → `1234567-Maria-Teste.pdf`

Todos os dados de exemplo são fictícios (paciente "Maria da Silva Teste",
registro `1234567`).

## O problema

Documentos escaneados costumam sair do scanner com nomes genéricos,
do tipo `20260101_120000.pdf`. Para achar um documento depois, é
preciso abrir um por um. Quando são dezenas ou centenas por dia,
renomear na mão vira o trabalho em si.

## Como funciona

1. **Vigia a pasta** — a cada 2 segundos, procura PDFs novos.
   Antes de processar, espera o arquivo terminar de ser gravado
   (tamanho estável), para não pegar um PDF pela metade.
2. **Lê o texto embutido primeiro** — com PyMuPDF (e pypdf como
   plano B). Se o PDF já tiver camada de texto, é rápido e fiel.
3. **Se for só imagem, usa OCR** — o PDF escaneado é, por dentro,
   uma foto da página, sem texto selecionável. Nesse caso o robô
   transforma cada página em imagem e lê com Tesseract OCR
   (`por+eng`).
4. **Extrai registro e nome com regex**
   - Registro: um número de 7 dígitos isolado — o que fica embaixo
     do código de barras, no topo do documento.
     `(?<!\d)(\d{7})(?!\d)` (não pega pedaço de CPF/telefone).
   - Nome: a primeira ocorrência do campo `Nome:` na seção do
     paciente. Só o primeiro e o último sobrenome vão para o nome
     do arquivo, sem espaços, separados por traço. Partículas
     (`de`, `da`, `do`) são ignoradas no sobrenome final, e nomes
     de instituição são pulados.
5. **Renomeia com segurança**
   - Se já existir um arquivo com esse nome, usa `-2`, `-3`…
     Nunca sobrescreve nem apaga nada.
   - Se não conseguir ler registro ou nome, move o arquivo para a
     subpasta `Revisar/` e anota no log — nada é apagado.
   - Arquivos já no formato final são ignorados.
6. **Registra tudo** em `renomear_guias.log`.

## Stack

- Python 3.14
- PyMuPDF / pypdf — leitura de PDF e renderização para OCR
- pytesseract + Tesseract OCR 5.5 — OCR (português + inglês)
- Pillow — imagens para o OCR
- Tkinter — interface gráfica (janela, sem CMD)
- `config.json` — pasta vigiada, regex, idioma do OCR, intervalo

## Como rodar (Windows)

Pré-requisito: Python instalado com "Add Python to PATH" marcado.

### Jeito com janela (recomendado)

1. Copie todos os arquivos desta pasta para uma pasta local,
   ex.: `Desktop\Documentos-para-renomear`.
2. Dê dois cliques em `Abrir-robo.vbs` — abre uma janela, sem CMD.
3. Na janela, clique em **"Instalar Tesseract"** (só na 1ª vez).
4. Clique em **"Renomear agora"** (renomeia o que já está na pasta)
   ou em **"Começar a vigiar"** (renomeia cada PDF novo que entrar,
   enquanto a janela estiver aberta). O resultado aparece na janela.

### Jeito por linha de comando

```bat
iniciar.bat            :: instala dependências/Tesseract e vigia sem parar
Renomear-agora.bat     :: renomeia o que já está na pasta e sai
python renomear_guias.py --once
python renomear_guias.py --folder "C:\caminho\Documentos-para-renomear"
```

> Em pastas de rede (caminho UNC, `\\servidor\...`), o CMD do
> Windows não aceita a pasta como diretório atual. Os `.bat` usam
> `pushd`, que cria uma letra de unidade temporária — e a versão
> com janela evita o problema, porque o Python lida com o caminho
> UNC diretamente. Prefira rodar a partir de uma pasta local.

## Testes

Só com dados fictícios — `test_renomear.py` cria PDFs sintéticos
(texto embutido e só-imagem) com a paciente fictícia
"Maria da Silva Teste", registro `1234567`, e verifica:

1. PDF com texto → `1234567-Maria-Teste.pdf`
2. PDF só-imagem (OCR) → mesmo nome (precisa do Tesseract instalado)
3. `--once` renomeia e usa `-2` sem sobrescrever
4. Arquivo ilegível vai para `Revisar/`, sem apagar

```bash
python test_renomear.py
```

Um PDF de exemplo fictício está em
`examples/exemplo-guia-ficticia.pdf` — pode rodar o robô sobre ele
para ver o rename acontecer.

## Arquivos

| Arquivo | Para que serve |
|---|---|
| `renomear_guias.py` | O robô (vigia, extrai, renomeia) |
| `renomear_guias_gui.pyw` | Interface gráfica em Tkinter |
| `Abrir-robo.vbs` | Abre a janela sem CMD |
| `iniciar.bat` | Liga o robô no CMD (instala dependências/Tesseract) |
| `Renomear-agora.bat` | Renomeia o que já está na pasta e sai |
| `config.json` | Configuração (pasta, regex, OCR, intervalo) |
| `test_renomear.py` | Testes com dados fictícios |
| `examples/exemplo-guia-ficticia.pdf` | PDF de exemplo fictício |

## English summary

A Python automation that watches a folder and renames scanned PDF
documents to `REGISTRATION-First-Last.pdf`, reading the registration
number and the name from inside the PDF. It tries embedded text
first (PyMuPDF/pypdf) and falls back to Tesseract OCR for image-only
scans, extracts the fields with regex, never overwrites (uses `-2`,
`-3`…), and moves unreadable files to a `Revisar/` folder instead of
deleting them. Includes a Tkinter GUI (`Renomear agora` / `Vigiar` /
`Instalar Tesseract`) and tests using only fictitious data.
