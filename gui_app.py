#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gui_app.py
==========

Interface gráfica para o organizador de fotos recuperadas. Reaproveita toda a
lógica já existente em organizar_fotos.py — este arquivo só adiciona a janela,
os botões e a barra de progresso por cima dela.

Pensada para ser empacotada com o PyInstaller num único .exe (veja o workflow
em .github/workflows/build-exe.yml), para quem vai usar não precisar instalar
Python nem o ExifTool separadamente.

Para rodar direto, sem empacotar:
    python gui_app.py
"""

from __future__ import annotations

import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

import organizar_fotos as core

APP_TITLE = "Organizador de Fotos Recuperadas (Canon JPG/CR3)"


class OperationCancelled(Exception):
    """Levantada quando o usuário clica em "Cancelar" durante o processo."""


# --------------------------------------------------------------------------- #
# Lógica (reaproveita as funções de organizar_fotos.py, só trocando
# print()/input() por callbacks que a interface gráfica consegue ler)
# --------------------------------------------------------------------------- #
def run_organize(source: Path, dest: Path, dry_run: bool, move: bool, log, progress, confirm,
                  should_cancel=lambda: False) -> dict:
    source = source.expanduser().resolve()
    dest = dest.expanduser().resolve()
    if not source.is_dir():
        raise ValueError(f"Pasta de origem não existe: {source}")
    for sub in (core.PHOTOS_FOLDER, core.NO_METADATA_FOLDER):
        p = dest / sub
        if p.exists() and any(p.iterdir()):
            raise ValueError(
                f"A pasta '{p}' já existe e não está vazia. "
                "Escolha outro destino ou esvazie-a para não sobrescrever nada."
            )

    exiftool = core.find_exiftool()

    log(f"Origem : {source}")
    log(f"Destino: {dest / core.PHOTOS_FOLDER}")
    log("")
    log("1/4 Procurando arquivos...")
    paths = core.scan(source, ignore=[dest / core.PHOTOS_FOLDER, dest / core.NO_METADATA_FOLDER])
    if not paths:
        log("Nenhum arquivo .JPG ou .CR3 encontrado.")
        return {"found": 0}
    log(f"    {len(paths)} arquivos encontrados.")

    def _on_progress_metadados(done, total):
        if should_cancel():
            raise OperationCancelled()
        progress("Lendo metadados", done, total)

    log("2/4 Lendo metadados (pode levar alguns minutos)...")
    metadata = core.read_metadata(exiftool, paths, on_progress=_on_progress_metadados)
    files = core.build_files(paths, metadata)

    if should_cancel():
        raise OperationCancelled()

    log("3/4 Verificando duplicatas e pareando JPG + CR3...")
    core.mark_duplicates(files)
    plan = core.build_plan(files)
    ops = core.build_operations(plan, dest)

    pairs = sum(1 for c in plan.captures if c.jpg and c.cr3)
    jpg_only = sum(1 for c in plan.captures if c.jpg and not c.cr3)
    cr3_only = sum(1 for c in plan.captures if c.cr3 and not c.jpg)
    log("")
    log("Resumo")
    log(f"  Fotos numeradas: {len(plan.captures)}")
    log(f"    - pares JPG + CR3 ....... {pairs}")
    log(f"    - só JPG ................ {jpg_only}")
    log(f"    - só CR3 ................ {cr3_only}")
    log(f"  Sem metadados ............. {len(plan.no_metadata)}")
    log(f"  Duplicatas ignoradas ...... {len(plan.duplicates)}")
    if plan.captures:
        first, last = plan.captures[0].reference.date, plan.captures[-1].reference.date
        log(f"  Período: {first:%d/%m/%Y %H:%M} até {last:%d/%m/%Y %H:%M}")
    log("")

    if dry_run:
        report = core.write_report(ops, dest, dry_run=True)
        log(f"Simulação concluída. Nada foi copiado.\nVeja o plano em: {report}")
        return {"report": report, "dry_run": True}

    if not confirm(f"Copiar os arquivos para '{dest}'?"):
        log("Cancelado. Nada foi alterado.")
        return {"cancelled": True}

    def _on_progress_copia(done, total):
        if should_cancel():
            raise OperationCancelled()
        progress("Copiando" if not move else "Movendo", done, total)

    log(f"4/4 {'Movendo' if move else 'Copiando'} arquivos...")
    core.execute(ops, move=move, dry_run=False, on_progress=_on_progress_copia)
    report = core.write_report(ops, dest, dry_run=False)
    log(f"Concluído! Relatório: {report}")
    return {"report": report, "dry_run": False}


def open_in_explorer(path: Path) -> None:
    """Abre a pasta no Explorador de Arquivos (ou equivalente). Nunca derruba a aplicação."""
    try:
        if sys.platform.startswith("win"):
            import os
            os.startfile(str(path))  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.run(["open", str(path)], check=False)
        else:
            subprocess.run(["xdg-open", str(path)], check=False)
    except Exception:
        pass


# --------------------------------------------------------------------------- #
# Interface
# --------------------------------------------------------------------------- #
class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("720x560")
        self.queue: "queue.Queue" = queue.Queue()
        self.busy = False
        self.last_dest: Path | None = None
        self.cancel_event = threading.Event()

        frame = ttk.Frame(root)
        frame.pack(fill="both", expand=True, padx=12, pady=12)

        self.source_var = tk.StringVar()
        self.dest_var = tk.StringVar()
        self.dry_run_var = tk.BooleanVar(value=True)
        self.move_var = tk.BooleanVar(value=False)

        self._folder_row(frame, "Pasta com as fotos recuperadas:", self.source_var, row=0)
        self._folder_row(frame, "Pasta de destino (a pasta DCIM será criada dentro dela):",
                          self.dest_var, row=2)

        options = ttk.Frame(frame)
        options.grid(row=4, column=0, columnspan=3, sticky="w", pady=(4, 8))
        ttk.Checkbutton(options, text="Apenas simular (não copia nada)",
                         variable=self.dry_run_var).pack(side="left", padx=(0, 16))
        ttk.Checkbutton(options, text="Mover em vez de copiar",
                         variable=self.move_var).pack(side="left")

        self.organize_button = ttk.Button(frame, text="Iniciar", command=self._start_organize)
        self.organize_button.grid(row=5, column=0, sticky="w", pady=(0, 8))

        self.cancel_button = ttk.Button(frame, text="Cancelar", command=self._cancel_organize,
                                        state="disabled")
        self.cancel_button.grid(row=5, column=1, sticky="w", pady=(0, 8))

        self.open_dest_button = ttk.Button(frame, text="Abrir pasta de destino",
                                            command=self._open_last_dest, state="disabled")
        self.open_dest_button.grid(row=5, column=2, sticky="w", pady=(0, 8))

        self.organize_progress = ttk.Progressbar(frame, mode="determinate")
        self.organize_progress.grid(row=6, column=0, columnspan=3, sticky="ew")

        self.progress_label_var = tk.StringVar(value="")
        ttk.Label(frame, textvariable=self.progress_label_var).grid(
            row=7, column=0, columnspan=3, sticky="w", pady=(0, 8)
        )

        self.organize_log = self._log_box(frame, row=8)

        frame.columnconfigure(1, weight=1)

        self.root.after(100, self._poll_queue)

    # ------------------------------------------------------------ utilidades
    def _folder_row(self, parent, label_text, var, row):
        ttk.Label(parent, text=label_text).grid(row=row, column=0, columnspan=3, sticky="w")
        entry = ttk.Entry(parent, textvariable=var)
        entry.grid(row=row + 1, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        ttk.Button(parent, text="Procurar...",
                   command=lambda: self._browse(var)).grid(row=row + 1, column=2, pady=(0, 6))

    def _browse(self, var: tk.StringVar):
        chosen = filedialog.askdirectory()
        if chosen:
            var.set(chosen)

    def _log_box(self, parent, row):
        box = scrolledtext.ScrolledText(parent, height=18, state="disabled", font=("Consolas", 9))
        box.grid(row=row, column=0, columnspan=3, sticky="nsew", pady=(4, 0))
        parent.rowconfigure(row, weight=1)
        return box

    def _append_log(self, widget, text: str):
        widget.configure(state="normal")
        widget.insert("end", text + "\n")
        widget.see("end")
        widget.configure(state="disabled")

    def _set_busy(self, busy: bool):
        self.busy = busy
        self.organize_button.configure(state="disabled" if busy else "normal")
        self.cancel_button.configure(state="normal" if busy else "disabled")

    # -------------------------------------------------------------- ações
    def _start_organize(self):
        if self.busy:
            return
        source = self.source_var.get().strip()
        dest = self.dest_var.get().strip()
        if not source or not dest:
            messagebox.showwarning(APP_TITLE, "Escolha a pasta de origem e a pasta de destino.")
            return

        self.organize_log.configure(state="normal")
        self.organize_log.delete("1.0", "end")
        self.organize_log.configure(state="disabled")
        self.organize_progress.configure(value=0, maximum=100)
        self.progress_label_var.set("")
        self.open_dest_button.configure(state="disabled")
        self.cancel_event = threading.Event()
        self._set_busy(True)

        dry_run = self.dry_run_var.get()
        move = self.move_var.get()

        def worker():
            def log(msg):
                self.queue.put(("log", msg))

            def progress(stage, done, total):
                self.queue.put(("progress", stage, done, total))

            def confirm(question):
                return self._confirm_sync(question)

            try:
                result = run_organize(Path(source), Path(dest), dry_run, move, log, progress, confirm,
                                       should_cancel=self.cancel_event.is_set)
                self.queue.put(("done", result, Path(dest)))
            except OperationCancelled:
                self.queue.put(("cancelled",))
            except SystemExit as e:
                # organizar_fotos.py usa SystemExit para erros "amigáveis"
                # (ex.: ExifTool não encontrado, ExifTool falhou). O texto do
                # erro fica em e.code.
                msg = e.code if isinstance(e.code, str) else str(e.code)
                self.queue.put(("error", msg))
            except Exception as e:  # noqa: BLE001
                self.queue.put(("error", str(e)))

        threading.Thread(target=worker, daemon=True).start()

    def _cancel_organize(self):
        if not self.busy or self.cancel_event.is_set():
            return
        self.cancel_event.set()
        self.cancel_button.configure(state="disabled")
        self._append_log(
            self.organize_log,
            "Cancelando... (aguardando o ponto seguro mais próximo para parar; "
            "arquivos já copiados até agora permanecem no destino)",
        )

    def _open_last_dest(self):
        if self.last_dest:
            open_in_explorer(self.last_dest)

    # ------------------------------------------------- confirmação síncrona
    def _confirm_sync(self, question: str) -> bool:
        """Chamado pela thread de trabalho; pede para a thread principal mostrar
        um messagebox e espera a resposta antes de continuar."""
        result = {}
        event = threading.Event()
        self.queue.put(("confirm", question, result, event))
        event.wait()
        return result.get("answer", False)

    # --------------------------------------------------------- fila/eventos
    def _poll_queue(self):
        try:
            while True:
                item = self.queue.get_nowait()
                kind = item[0]

                if kind == "log":
                    self._append_log(self.organize_log, item[1])

                elif kind == "progress":
                    _, stage, done, total = item
                    if total:
                        self.organize_progress.configure(maximum=total, value=done)
                        percentual = done * 100 // total
                        self.progress_label_var.set(f"{stage}: {done}/{total} ({percentual}%)")

                elif kind == "confirm":
                    _, question, result, event = item
                    result["answer"] = messagebox.askyesno(APP_TITLE, question)
                    event.set()

                elif kind == "done":
                    _, result, dest = item
                    self._set_busy(False)
                    self.organize_progress.configure(value=self.organize_progress["maximum"])
                    if self.progress_label_var.get():
                        self.progress_label_var.set(
                            self.progress_label_var.get().rsplit("(", 1)[0] + "(100%)"
                        )
                    if result and result.get("report"):
                        self.last_dest = dest
                        self.open_dest_button.configure(state="normal")

                elif kind == "error":
                    _, msg = item
                    self._set_busy(False)
                    self._append_log(self.organize_log, f"ERRO: {msg}")
                    messagebox.showerror(APP_TITLE, msg)

                elif kind == "cancelled":
                    self._set_busy(False)
                    self._append_log(self.organize_log, "Processo cancelado pelo usuário.")

        except queue.Empty:
            pass
        self.root.after(100, self._poll_queue)


def main() -> int:
    root = tk.Tk()
    App(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
