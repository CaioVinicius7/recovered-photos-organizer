#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
organizar_fotos.py
==================

Organiza fotos .JPG e .CR3 (Canon) recuperadas por software (ex.: PhotoRec).

O que faz:
  1. Percorre a pasta de origem e todas as subpastas procurando .jpg/.jpeg/.cr3.
  2. Lê os metadados de todos os arquivos com o ExifTool (uma única chamada).
  3. Agrupa o JPG e o CR3 da mesma foto (mesma câmera + data/hora + fração de
     segundo) em uma "captura".
  4. Ordena as capturas da mais antiga para a mais recente e numera, seguindo o
     padrão DCF (Design rule for Camera File systems) usado pelas câmeras:
     <destino>/DCIM/100CANON/IMG_0001.JPG, IMG_0002.JPG... (4 dígitos sempre).
     O JPG e o CR3 da mesma foto recebem o mesmo número. A cada 9999 capturas,
     uma nova subpasta é criada (101CANON, 102CANON...), como a própria câmera
     faria.
  5. Copia (ou move, com --move/-m) tudo para essa estrutura.

Por que o padrão DCF importa: só com essa estrutura exata (subpasta numerada +
nomes de 4 dígitos) uma câmera consegue reconhecer as fotos se o cartão for
reutilizado nela. Mesmo seguindo o padrão, não há garantia de 100% de
compatibilidade — a câmera também usa contadores internos próprios.

Regras adicionais:
  - Arquivos sem data nos metadados (corrompidos, prévias extraídas de CR3 etc.)
    vão para <destino>/SEM_METADATA/ com o nome original.
  - Duplicatas exatas (conteúdo idêntico byte a byte) são copiadas apenas uma vez.
  - Extensões são padronizadas em maiúsculas (.JPG / .CR3), como a Canon faz.
  - Um relatório CSV (origem -> destino) é gravado na pasta de destino.

Uso:
  Com dois cliques (sem argumentos): abre janelas para escolher as pastas.

  Pelo terminal:
    python organizar_fotos.py --source "D:\\recuperadas" --dest "D:\\fotos"
    python organizar_fotos.py -s ... -d ... --dry-run   (não copia nada, abreviado: -n)
    python organizar_fotos.py -s ... -d ... --move      (move em vez de copiar, abreviado: -m)

Requisitos:
  - Python 3.8 ou superior.
  - ExifTool (https://exiftool.org): coloque o exiftool.exe na mesma pasta deste
    script (Windows) ou instale-o no sistema (macOS/Linux).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

JPG_EXTENSIONS = {".jpg", ".jpeg"}
RAW_EXTENSIONS = {".cr3"}
EXTENSIONS = JPG_EXTENSIONS | RAW_EXTENSIONS

PHOTOS_FOLDER = "DCIM"
NO_METADATA_FOLDER = "SEM_METADATA"
PREFIX = "IMG_"

# Estrutura exigida pelo padrão DCF (Design rule for Camera File systems),
# usado pelas câmeras para reconhecer fotos num cartão: uma subpasta numerada
# dentro de DCIM (ex.: "100CANON") e nomes de arquivo com 4 dígitos
# (IMG_0001.JPG). Sem isso a câmera ignora os arquivos.
CAMERA_FOLDER_SUFFIX = "CANON"
CAMERA_FOLDER_START = 100       # primeira subpasta: 100CANON
CAPTURES_PER_FOLDER = 9999      # cada subpasta aceita no máximo IMG_0001..IMG_9999


def camera_folder(number: int) -> str:
    """Nome da subpasta DCF para a captura de número `number` (1-based)."""
    index = CAMERA_FOLDER_START + (number - 1) // CAPTURES_PER_FOLDER
    return f"{index}{CAMERA_FOLDER_SUFFIX}"


def camera_local_number(number: int) -> int:
    """Número do arquivo (1-9999) dentro da subpasta DCF correspondente."""
    return ((number - 1) % CAPTURES_PER_FOLDER) + 1

TAGS = [
    "DateTimeOriginal",
    "SubSecTimeOriginal",
    "CreateDate",
    "SerialNumber",
    "InternalSerialNumber",
    "Model",
    "FileNumber",
    "ShutterCount",
]


# --------------------------------------------------------------------------- #
# Estruturas
# --------------------------------------------------------------------------- #
@dataclass
class PhotoFile:
    path: Path
    kind: str  # "JPG" ou "CR3"
    date: Optional[datetime] = None
    subsec: str = ""
    camera: str = ""
    canon_number: Optional[int] = None  # FileNumber/ShutterCount, se existir
    duplicate_of: Optional["PhotoFile"] = None

    @property
    def subsec_value(self) -> float:
        """Fração de segundo como número (ex.: '05' -> 0.05)."""
        return float("0." + self.subsec) if self.subsec.isdigit() else 0.0


@dataclass
class Capture:
    """Uma foto: até 1 JPG e até 1 CR3 do mesmo disparo."""
    jpg: Optional[PhotoFile] = None
    cr3: Optional[PhotoFile] = None
    number: int = 0

    @property
    def files(self) -> list:
        return [f for f in (self.jpg, self.cr3) if f is not None]

    @property
    def reference(self) -> PhotoFile:
        return self.cr3 or self.jpg  # type: ignore[return-value]

    def sort_key(self):
        r = self.reference
        return (r.date, r.subsec_value, r.canon_number or 0, str(r.path).lower())


@dataclass
class Plan:
    captures: list = field(default_factory=list)
    no_metadata: list = field(default_factory=list)
    duplicates: list = field(default_factory=list)


# --------------------------------------------------------------------------- #
# ExifTool
# --------------------------------------------------------------------------- #
def _preparar_exiftool_persistente(origem_exe: Path) -> Path:
    """No .exe empacotado (PyInstaller --onefile), o ExifTool e a pasta
    'exiftool_files' vêm dentro da pasta temporária de extração (_MEIxxxxx),
    que é recriada do zero a cada execução do programa. O lançador do
    ExifTool no Windows tem se mostrado instável quando roda de dentro dessa
    pasta temporária (erro "Can't locate strict.pm in @INC"), mesmo com o
    diretório de trabalho correto.

    Para evitar isso, copiamos o ExifTool uma única vez para uma pasta fixa
    e estável em %LOCALAPPDATA%, e passamos a rodar sempre a partir dali —
    o mesmo tipo de local onde uma instalação manual do ExifTool funciona
    normalmente. Nas próximas execuções, se a cópia já existir e tiver o
    mesmo tamanho, ela não é refeita.
    """
    pasta_files_origem = origem_exe.parent / "exiftool_files"
    if not pasta_files_origem.is_dir():
        return origem_exe  # formato antigo (PAR), sem pasta de suporte: nada a fazer

    base = os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()
    destino_dir = Path(base) / "OrganizadorDeFotosRecuperadas" / "exiftool"
    destino_exe = destino_dir / origem_exe.name
    destino_files = destino_dir / "exiftool_files"

    try:
        precisa_copiar = (
            not destino_exe.is_file()
            or destino_exe.stat().st_size != origem_exe.stat().st_size
            or not destino_files.is_dir()
        )
        if precisa_copiar:
            destino_dir.mkdir(parents=True, exist_ok=True)
            if destino_files.exists():
                shutil.rmtree(destino_files, ignore_errors=True)
            shutil.copy2(origem_exe, destino_exe)
            shutil.copytree(pasta_files_origem, destino_files)
        return destino_exe
    except OSError:
        # Se não conseguirmos copiar por qualquer motivo (permissão, disco
        # cheio etc.), seguimos com o caminho original em vez de travar.
        return origem_exe


def find_exiftool() -> str:
    """Procura o ExifTool ao lado do script/executável e depois no PATH."""
    frozen = getattr(sys, "frozen", False)
    if frozen:  # executável gerado pelo PyInstaller
        bases = [Path(sys.executable).parent, Path(getattr(sys, "_MEIPASS", "."))]
    else:
        bases = [Path(__file__).resolve().parent]

    names = ["exiftool.exe", "exiftool"] if os.name == "nt" else ["exiftool"]
    for base in bases:
        # a própria pasta e subpastas como 'exiftool' ou 'exiftool-13.64_64' (zip extraído)
        folders = [base] + sorted((p for p in base.glob("exiftool*") if p.is_dir()), reverse=True)
        for folder in folders:
            for name in names:
                candidate = folder / name
                if candidate.is_file():
                    if frozen and os.name == "nt":
                        return str(_preparar_exiftool_persistente(candidate))
                    return str(candidate)
        # Zip do ExifTool extraído sem renomear: cria 'exiftool.exe' ao lado do
        # 'exiftool(-k).exe' (a versão '-k' pausa no final e não serve para uso automático).
        for folder in folders:
            original = folder / "exiftool(-k).exe"
            if original.is_file():
                copy = folder / "exiftool.exe"
                try:
                    shutil.copy2(original, copy)
                    return str(copy)
                except OSError:
                    raise SystemExit(
                        f"Encontrei '{original}'. Renomeie esse arquivo para 'exiftool.exe' "
                        "(mantendo a pasta 'exiftool_files' ao lado) e rode novamente."
                    )

    for name in names:
        found = shutil.which(name)
        if found:
            return found

    raise SystemExit(
        "ExifTool não encontrado.\n"
        "  Windows: baixe em https://exiftool.org, extraia, renomeie 'exiftool(-k).exe' "
        "para 'exiftool.exe' e coloque-o (com a pasta 'exiftool_files') ao lado deste script.\n"
        "  macOS:   instale o pacote de https://exiftool.org ou rode 'brew install exiftool'."
    )


BATCH_SIZE = 150  # arquivos por chamada ao ExifTool; controla a granularidade do progresso

# No Windows, uma janela de prompt pisca na tela a cada chamada de subprocesso
# quando o programa principal roda sem console (caso do .exe da interface
# gráfica). Esta flag evita que essa janela apareça.
_SUBPROCESS_FLAGS = {}
if sys.platform.startswith("win"):
    _SUBPROCESS_FLAGS["creationflags"] = subprocess.CREATE_NO_WINDOW


def _read_batch(exiftool: str, files: list) -> list:
    """Chama o ExifTool uma vez para um lote de arquivos e devolve a lista de itens JSON."""
    with tempfile.NamedTemporaryFile("w", suffix=".args", delete=False, encoding="utf-8") as f:
        argfile = f.name
        for line in ["-json", "-charset", "filename=utf8", "-api", "largefilesupport=1",
                     "-q", "-q", "-m"] + ["-" + t for t in TAGS]:
            f.write(line + "\n")
        for path in files:
            f.write(str(path) + "\n")

    try:
        proc = subprocess.run(
            [exiftool, "-@", argfile],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            # O lançador do ExifTool no Windows localiza a pasta 'exiftool_files'
            # (com os módulos do Perl) de forma relativa ao diretório de trabalho
            # atual, não ao caminho do próprio executável. Sem fixar o 'cwd' aqui,
            # ele herda o diretório de onde o programa foi aberto (ex.: a Área de
            # Trabalho), que não tem relação com a pasta onde o ExifTool está de
            # fato (dentro da pasta temporária do .exe empacotado), causando o erro
            # "Can't locate strict.pm in @INC". Forçamos o cwd para a pasta que
            # realmente contém o exiftool.exe e a 'exiftool_files' ao lado dele.
            cwd=os.path.dirname(os.path.abspath(exiftool)) or None,
            **_SUBPROCESS_FLAGS,
        )
    finally:
        os.unlink(argfile)

    output = proc.stdout.decode("utf-8", errors="replace").strip()
    if proc.returncode != 0 or not output:
        stderr = proc.stderr.decode("utf-8", errors="replace").strip()
        detalhe = stderr or "(sem mensagem de erro; o ExifTool não produziu saída nenhuma)"
        raise SystemExit(
            f"O ExifTool falhou ao ler um lote de {len(files)} arquivo(s) "
            f"(código de saída {proc.returncode}): {detalhe}"
        )
    try:
        return json.loads(output)
    except json.JSONDecodeError as e:
        raise SystemExit(f"Não consegui interpretar a saída do ExifTool: {e}")


def read_metadata(exiftool: str, files: list, on_progress=None) -> dict:
    """Lê os metadados de todos os arquivos, em lotes, mostrando o progresso.

    Os caminhos de cada lote são passados por um arquivo de argumentos em UTF-8,
    o que evita problemas com acentos e com o limite de tamanho da linha de comando.

    `on_progress`, se informado, é chamado como on_progress(processed, total) a
    cada lote, no lugar da impressão padrão no console (usado pela interface
    gráfica). Sem esse parâmetro, o comportamento continua o mesmo de sempre.
    """
    total = len(files)
    if not total:
        return {}

    result = {}
    processed = 0
    for start in range(0, total, BATCH_SIZE):
        batch = files[start:start + BATCH_SIZE]
        for item in _read_batch(exiftool, batch):
            source = item.get("SourceFile")
            if source:
                result[os.path.normcase(os.path.abspath(source))] = item
        processed += len(batch)
        if on_progress:
            on_progress(processed, total)
        else:
            percentage = processed * 100 // total
            print(f"    {processed}/{total} arquivos lidos ({percentage}%)", end="\r", flush=True)
    if not on_progress:
        print()
    return result


def parse_date(value) -> Optional[datetime]:
    if not value or not isinstance(value, str):
        return None
    text = value.strip()[:19]  # 'YYYY:MM:DD HH:MM:SS'
    if text.startswith("0000"):
        return None
    try:
        return datetime.strptime(text, "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return None


def to_int(value) -> Optional[int]:
    try:
        return int(str(value).split("-")[-1])  # FileNumber pode vir como '100-1234'
    except (TypeError, ValueError):
        return None


# --------------------------------------------------------------------------- #
# Etapas
# --------------------------------------------------------------------------- #
def scan(source: Path, ignore: list) -> list:
    found = []
    ignore_resolved = [p.resolve() for p in ignore]
    for root, dirs, names in os.walk(source):
        root_path = Path(root).resolve()
        # não entra na pasta de destino caso ela esteja dentro da origem
        dirs[:] = [d for d in dirs
                   if not any((root_path / d) == ig or ig in (root_path / d).parents for ig in ignore_resolved)]
        for name in names:
            if Path(name).suffix.lower() in EXTENSIONS:
                found.append(root_path / name)
    found.sort(key=lambda p: str(p).lower())
    return found


def build_files(paths: list, metadata: dict) -> list:
    files = []
    for path in paths:
        meta = metadata.get(os.path.normcase(os.path.abspath(path)), {})
        kind = "CR3" if path.suffix.lower() in RAW_EXTENSIONS else "JPG"
        date = parse_date(meta.get("DateTimeOriginal")) or parse_date(meta.get("CreateDate"))
        camera = str(meta.get("SerialNumber") or meta.get("InternalSerialNumber") or meta.get("Model") or "")
        number = to_int(meta.get("FileNumber")) or to_int(meta.get("ShutterCount"))
        files.append(PhotoFile(
            path=path,
            kind=kind,
            date=date,
            subsec=str(meta.get("SubSecTimeOriginal") or "").strip(),
            camera=camera.strip(),
            canon_number=number,
        ))
    return files


def hash_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def mark_duplicates(files: list) -> None:
    """Marca arquivos com conteúdo idêntico. Só calcula hash de arquivos de mesmo tamanho."""
    by_size = defaultdict(list)
    for f in files:
        by_size[(f.kind, f.path.stat().st_size)].append(f)

    for group in by_size.values():
        if len(group) < 2:
            continue
        seen = {}
        for f in group:
            h = hash_file(f.path)
            if h in seen:
                f.duplicate_of = seen[h]
            else:
                seen[h] = f


def pair_files(files: list) -> list:
    """Agrupa JPG + CR3 do mesmo disparo em capturas."""
    groups = defaultdict(lambda: {"JPG": [], "CR3": []})
    for f in files:
        key = (f.camera, f.date, f.subsec)
        groups[key][f.kind].append(f)

    captures = []
    for g in groups.values():
        jpgs, cr3s = g["JPG"], g["CR3"]
        # Caso comum: 1 JPG + 1 CR3, ou só um deles.
        if len(jpgs) <= 1 and len(cr3s) <= 1:
            captures.append(Capture(jpg=jpgs[0] if jpgs else None, cr3=cr3s[0] if cr3s else None))
            continue

        # Vários arquivos no mesmo instante (ex.: sem fração de segundo):
        # tenta casar pelo número do arquivo da Canon; o resto fica separado.
        remaining_cr3 = list(cr3s)
        for j in jpgs:
            match = None
            if j.canon_number is not None:
                match = next((c for c in remaining_cr3 if c.canon_number == j.canon_number), None)
            if match:
                remaining_cr3.remove(match)
            captures.append(Capture(jpg=j, cr3=match))
        for c in remaining_cr3:
            captures.append(Capture(cr3=c))
    return captures


def build_plan(files: list) -> Plan:
    plan = Plan()
    unique = []
    for f in files:
        if f.duplicate_of is not None:
            plan.duplicates.append(f)
        elif f.date is None:
            plan.no_metadata.append(f)
        else:
            unique.append(f)

    plan.captures = sorted(pair_files(unique), key=Capture.sort_key)
    for i, cap in enumerate(plan.captures, start=1):
        cap.number = i
    return plan


def free_name(folder: Path, name: str, used: set) -> Path:
    dest = folder / name
    base, ext = Path(name).stem, Path(name).suffix
    n = 1
    while dest.name.lower() in used or dest.exists():
        dest = folder / f"{base}_{n}{ext}"
        n += 1
    used.add(dest.name.lower())
    return dest


def build_operations(plan: Plan, dest: Path) -> list:
    """Lista de (origem, destino, situação, data) a executar."""
    ops = []
    photos_folder = dest / PHOTOS_FOLDER
    no_meta_folder = dest / NO_METADATA_FOLDER

    for cap in plan.captures:
        folder = photos_folder / camera_folder(cap.number)
        local_number = camera_local_number(cap.number)
        for f in cap.files:
            new_path = folder / f"{PREFIX}{local_number:04d}.{f.kind}"
            status = "par JPG+CR3" if cap.jpg and cap.cr3 else f"só {f.kind}"
            ops.append((f.path, new_path, status, f.date))

    used = set()
    for f in plan.no_metadata:
        new_path = free_name(no_meta_folder, f.path.stem + "." + f.kind, used)
        ops.append((f.path, new_path, "sem metadados", None))

    for f in plan.duplicates:
        ops.append((f.path, None, f"duplicata de {f.duplicate_of.path}", f.date))
    return ops


def execute(ops: list, move: bool, dry_run: bool, on_progress=None) -> int:
    """`on_progress`, se informado, é chamado como on_progress(done, total) a cada
    arquivo copiado/movido, no lugar da impressão padrão no console."""
    total = sum(1 for _, d, _, _ in ops if d is not None)
    done = 0
    for src, dest, _, _ in ops:
        if dest is None or dry_run:
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        if move:
            shutil.move(str(src), str(dest))
        else:
            shutil.copy2(src, dest)
        done += 1
        if on_progress:
            on_progress(done, total)
        elif done % 20 == 0 or done == total:
            percentage = done * 100 // total
            print(f"    {done}/{total} arquivos copiados ({percentage}%)", end="\r", flush=True)
    if done and not on_progress:
        print()
    return done


def write_report(ops: list, dest: Path, dry_run: bool) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    name = f"{'simulacao' if dry_run else 'relatorio'}_{timestamp}.csv"
    path = dest / name
    # utf-8-sig + ';' para abrir direto no Excel em português
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["origem", "destino", "situacao", "data_foto"])
        for src, d, status, date in ops:
            w.writerow([str(src), str(d) if d else "(não copiado)", status,
                        date.strftime("%d/%m/%Y %H:%M:%S") if date else ""])
    return path


# --------------------------------------------------------------------------- #
# Interface
# --------------------------------------------------------------------------- #
def choose_folders() -> tuple:
    """Abre janelas para escolher as pastas; se não houver interface gráfica, pergunta no terminal."""
    try:
        import tkinter as tk
        from tkinter import filedialog

        window = tk.Tk()
        window.withdraw()
        window.attributes("-topmost", True)
        source = filedialog.askdirectory(title="Selecione a pasta com os arquivos RECUPERADOS")
        if not source:
            raise SystemExit("Nenhuma pasta de origem selecionada.")
        dest = filedialog.askdirectory(
            title="Selecione a pasta de DESTINO (a pasta DCIM será criada dentro dela)")
        window.destroy()
        if not dest:
            raise SystemExit("Nenhuma pasta de destino selecionada.")
        return Path(source), Path(dest)
    except (ImportError, RuntimeError, Exception) as e:  # noqa: BLE001
        if isinstance(e, SystemExit):
            raise
        source = input("Caminho da pasta com os arquivos recuperados: ").strip().strip('"')
        dest = input("Caminho da pasta de destino: ").strip().strip('"')
        return Path(source), Path(dest)


def confirm(question: str) -> bool:
    answer = input(f"{question} [s/n]: ").strip().lower()
    return answer in ("s", "sim", "y", "yes")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Renomeia fotos JPG/CR3 recuperadas para IMG_N em ordem cronológica, dentro de DCIM.")
    parser.add_argument("--source", "-s", dest="source",
                         help="pasta com os arquivos recuperados")
    parser.add_argument("--dest", "-d", dest="dest",
                         help="pasta onde será criada a pasta DCIM")
    parser.add_argument("--dry-run", "-n", dest="dry_run", action="store_true",
                         help="só gera o relatório, não copia nada")
    parser.add_argument("--move", "-m", dest="move", action="store_true",
                         help="move os arquivos em vez de copiar")
    parser.add_argument("--yes", "-y", dest="yes", action="store_true",
                         help="não pede confirmação")
    args = parser.parse_args(argv)

    interactive_mode = not (args.source and args.dest)
    if interactive_mode:
        source, dest = choose_folders()
    else:
        source, dest = Path(args.source), Path(args.dest)

    source, dest = source.expanduser().resolve(), dest.expanduser().resolve()
    if not source.is_dir():
        raise SystemExit(f"Pasta de origem não existe: {source}")
    for sub in (PHOTOS_FOLDER, NO_METADATA_FOLDER):
        p = dest / sub
        if p.exists() and any(p.iterdir()):
            raise SystemExit(f"A pasta '{p}' já existe e não está vazia. "
                             "Escolha outro destino ou esvazie-a para não sobrescrever nada.")

    exiftool = find_exiftool()

    print(f"\nOrigem : {source}\nDestino: {dest / PHOTOS_FOLDER}\n")
    print("1/4 Procurando arquivos...")
    paths = scan(source, ignore=[dest / PHOTOS_FOLDER, dest / NO_METADATA_FOLDER])
    if not paths:
        print("Nenhum arquivo .JPG ou .CR3 encontrado.")
        return 0
    print(f"    {len(paths)} arquivos encontrados.")

    print("2/4 Lendo metadados (pode levar alguns minutos)...")
    metadata = read_metadata(exiftool, paths)
    files = build_files(paths, metadata)

    print("3/4 Verificando duplicatas e pareando JPG + CR3...")
    mark_duplicates(files)
    plan = build_plan(files)
    ops = build_operations(plan, dest)

    pairs = sum(1 for c in plan.captures if c.jpg and c.cr3)
    jpg_only = sum(1 for c in plan.captures if c.jpg and not c.cr3)
    cr3_only = sum(1 for c in plan.captures if c.cr3 and not c.jpg)
    if plan.captures:
        first_folder = camera_folder(1)
        last_folder = camera_folder(len(plan.captures))
        if first_folder == last_folder:
            pasta_desc = f"DCIM/{first_folder}"
        else:
            pasta_desc = f"DCIM/{first_folder} até DCIM/{last_folder}"
        nomeacao = (f"{pasta_desc}, de {PREFIX}0001 até "
                    f"{PREFIX}{camera_local_number(len(plan.captures)):04d} por pasta")
    else:
        nomeacao = "nenhuma"
    print(f"""
Resumo
  Fotos numeradas: {len(plan.captures)} ({nomeacao})
    - pares JPG + CR3 ....... {pairs}
    - só JPG ................ {jpg_only}
    - só CR3 ................ {cr3_only}
  Sem metadados (-> {NO_METADATA_FOLDER}) .. {len(plan.no_metadata)}
  Duplicatas ignoradas ...... {len(plan.duplicates)}
""")
    if plan.captures:
        first, last = plan.captures[0].reference.date, plan.captures[-1].reference.date
        print(f"  Período: {first:%d/%m/%Y %H:%M} até {last:%d/%m/%Y %H:%M}\n")

    if args.dry_run:
        report = write_report(ops, dest, dry_run=True)
        print(f"Simulação concluída. Nada foi copiado.\nVeja o plano em: {report}")
        return 0

    action = "Mover" if args.move else "Copiar"
    if not args.yes and not confirm(f"{action} os arquivos para '{dest}'?"):
        print("Cancelado. Nada foi alterado.")
        return 0

    print(f"4/4 {'Movendo' if args.move else 'Copiando'} arquivos...")
    execute(ops, move=args.move, dry_run=False)
    report = write_report(ops, dest, dry_run=False)
    print(f"\nConcluído! Relatório: {report}")
    return 0


if __name__ == "__main__":
    interactive = len(sys.argv) == 1
    try:
        exit_code = main()
    except SystemExit as e:
        if isinstance(e.code, str):
            print(f"\nERRO: {e.code}")
        exit_code = 1 if e.code not in (None, 0) else 0
    except KeyboardInterrupt:
        print("\nInterrompido pelo usuário.")
        exit_code = 1
    if interactive:  # aberto com dois cliques: não fechar a janela sem o usuário ver
        input("\nPressione Enter para sair...")
    sys.exit(exit_code)
