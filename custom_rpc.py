"""
Custom Discord Rich Presence — простое приложение для Windows.

Установка:
    pip install pypresence

Запуск:
    python custom_rpc.py

Сборка в .exe:
    pip install pyinstaller
    pyinstaller --onefile --noconsole --name CustomRPC custom_rpc.py
"""

import json
import os
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

from pypresence import Presence

CONFIG_DIR = os.path.join(os.getenv("APPDATA", os.path.expanduser("~")), "CustomRPC")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")

DEFAULTS = {
    "client_id": "",
    "details": "",
    "state": "",
    "large_image": "",
    "large_text": "",
    "small_image": "",
    "small_text": "",
    "btn1_label": "",
    "btn1_url": "",
    "btn2_label": "",
    "btn2_url": "",
    "timer": True,
}


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Custom Discord RPC")
        self.resizable(False, False)

        self.rpc = None
        self.connected = False
        self.start_time = None

        self.vars = {}
        self._load_config()
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    # ---------- конфиг ----------
    def _load_config(self):
        data = dict(DEFAULTS)
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data.update(json.load(f))
        except (FileNotFoundError, json.JSONDecodeError):
            pass
        for key, value in data.items():
            self.vars[key] = tk.BooleanVar(value=value) if key == "timer" else tk.StringVar(value=value)

    def _save_config(self):
        os.makedirs(CONFIG_DIR, exist_ok=True)
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump({k: v.get() for k, v in self.vars.items()}, f, ensure_ascii=False, indent=2)

    # ---------- интерфейс ----------
    def _build_ui(self):
        pad = {"padx": 8, "pady": 4}
        frm = ttk.Frame(self, padding=12)
        frm.grid()

        fields = [
            ("Application ID *", "client_id"),
            ("Верхняя строка (можно пусто)", "details"),
            ("Описание (нижняя строка)", "state"),
            ("Большая картинка (ключ или https-ссылка)", "large_image"),
            ("Подпись большой картинки", "large_text"),
            ("Малая картинка (ключ или https-ссылка)", "small_image"),
            ("Подпись малой картинки", "small_text"),
            ("Кнопка 1 — текст", "btn1_label"),
            ("Кнопка 1 — ссылка", "btn1_url"),
            ("Кнопка 2 — текст", "btn2_label"),
            ("Кнопка 2 — ссылка", "btn2_url"),
        ]
        for row, (label, key) in enumerate(fields):
            ttk.Label(frm, text=label).grid(row=row, column=0, sticky="w", **pad)
            ttk.Entry(frm, textvariable=self.vars[key], width=48).grid(row=row, column=1, **pad)

        r = len(fields)
        ttk.Checkbutton(frm, text="Показывать таймер «прошло времени»", variable=self.vars["timer"]).grid(
            row=r, column=0, columnspan=2, sticky="w", **pad
        )

        btns = ttk.Frame(frm)
        btns.grid(row=r + 1, column=0, columnspan=2, pady=8)
        self.btn_start = ttk.Button(btns, text="Запустить", command=self.start)
        self.btn_start.grid(row=0, column=0, padx=4)
        self.btn_update = ttk.Button(btns, text="Обновить", command=self.update_presence, state="disabled")
        self.btn_update.grid(row=0, column=1, padx=4)
        self.btn_stop = ttk.Button(btns, text="Остановить", command=self.stop, state="disabled")
        self.btn_stop.grid(row=0, column=2, padx=4)

        self.status = ttk.Label(frm, text="Не запущено", foreground="gray")
        self.status.grid(row=r + 2, column=0, columnspan=2, sticky="w", **pad)

    def set_status(self, text, color="gray"):
        self.after(0, lambda: self.status.config(text=text, foreground=color))

    def set_running(self, running):
        def apply():
            self.btn_start.config(state="disabled" if running else "normal")
            self.btn_update.config(state="normal" if running else "disabled")
            self.btn_stop.config(state="normal" if running else "disabled")

        self.after(0, apply)

    # ---------- логика RPC ----------
    def _build_payload(self):
        v = {k: var.get().strip() if k != "timer" else var.get() for k, var in self.vars.items()}

        for key in ("details", "state"):
            if v[key] and len(v[key]) < 2:
                raise ValueError("Текстовые поля Discord должны быть не короче 2 символов.")

        payload = {}
        if v["details"]:
            payload["details"] = v["details"][:128]
        if v["state"]:
            payload["state"] = v["state"][:128]
        if v["large_image"]:
            payload["large_image"] = v["large_image"]
            if v["large_text"]:
                payload["large_text"] = v["large_text"][:128]
        if v["small_image"]:
            payload["small_image"] = v["small_image"]
            if v["small_text"]:
                payload["small_text"] = v["small_text"][:128]

        buttons = []
        for i in (1, 2):
            label, url = v[f"btn{i}_label"], v[f"btn{i}_url"]
            if label and url:
                if not url.startswith(("http://", "https://")):
                    raise ValueError(f"Ссылка кнопки {i} должна начинаться с http:// или https://")
                buttons.append({"label": label[:32], "url": url})
        if buttons:
            payload["buttons"] = buttons

        if v["timer"] and self.start_time:
            payload["start"] = self.start_time
        if not payload:
            raise ValueError("Заполните хотя бы одно поле или включите таймер.")
        return payload

    def start(self):
        client_id = self.vars["client_id"].get().strip()
        if not client_id.isdigit():
            messagebox.showerror("Ошибка", "Application ID должен состоять из цифр.")
            return
        self.start_time = int(time.time())
        try:
            payload = self._build_payload()
        except ValueError as e:
            messagebox.showerror("Ошибка", str(e))
            return

        self._save_config()
        self.btn_start.config(state="disabled")
        self.set_status("Подключение к Discord…", "orange")
        threading.Thread(target=self._connect, args=(client_id, payload), daemon=True).start()

    def _connect(self, client_id, payload):
        try:
            self.rpc = Presence(client_id)
            self.rpc.connect()
            self.rpc.update(**payload)
            self.connected = True
            self.set_status("Активность отображается ✔", "green")
            self.set_running(True)
        except Exception as e:  # noqa: BLE001
            self.connected = False
            self.rpc = None
            self.set_status(f"Ошибка: {e}", "red")
            self.after(0, lambda: self.btn_start.config(state="normal"))

    def update_presence(self):
        if not (self.connected and self.rpc):
            return
        try:
            payload = self._build_payload()
        except ValueError as e:
            messagebox.showerror("Ошибка", str(e))
            return
        self._save_config()

        def run():
            try:
                self.rpc.update(**payload)
                self.set_status("Обновлено ✔", "green")
            except Exception as e:  # noqa: BLE001
                self.set_status(f"Ошибка: {e}", "red")

        threading.Thread(target=run, daemon=True).start()

    def stop(self):
        def run():
            try:
                if self.rpc:
                    self.rpc.clear()
                    self.rpc.close()
            except Exception:  # noqa: BLE001
                pass
            self.rpc = None
            self.connected = False
            self.set_status("Остановлено", "gray")
            self.set_running(False)

        threading.Thread(target=run, daemon=True).start()

    def on_close(self):
        self._save_config()
        try:
            if self.rpc:
                self.rpc.close()
        except Exception:  # noqa: BLE001
            pass
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
