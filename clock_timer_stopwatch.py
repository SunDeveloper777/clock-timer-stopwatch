# -*- coding: utf-8 -*-
"""
Analog clock + multiple timers + stopwatch.
Dark theme in Telegram (desktop dark) colors.
Standard library only (tkinter, winsound on Windows).
"""

import json
import math
import os
import struct
import tempfile
import time
import tkinter as tk
import wave
from tkinter import ttk

try:
    import winsound
except ImportError:
    winsound = None

# Colors (dark Telegram-like theme)
BG       = "#050b1a"   # dark background
SURFACE  = "#0d1b2a"   # fields, lists, dial
SURFACE2 = "#071223"   # inactive tabs
SELECT   = "#1f4e79"   # selected row/tab
LINE     = "#1f3b5c"   # borders
TEXT     = "#e6f1ff"   # light bluish text
MUTED    = "#4a6fa5"   # markers / secondary text
ACCENT   = "#3fa9f5"   # blue for filled buttons
ACCENT_L = "#9db4ff"   # light blue for active text
ACCENT_D = "#2e7db8"   # darker accent (pressed button)
HOUR_C   = "#ffffff"   # hour hand
MIN_C    = "#9db4ff"   # minute hand
SEC_C    = "#3fa9f5"   # second hand
HUB_F    = "#1f4e79"   # center hub
HUB_O    = "#0a223d"   # hub outline
DANGER   = "#e24b4b"   # alarm red

# Timer alarm melodies: name -> list of (frequency Hz, duration ms)
SOUNDS = {
    "Alarm":   [(880, 250), (1175, 250), (1568, 350)],
    "Melody":  [(523, 180), (659, 180), (784, 180), (1047, 360),
                 (784, 180), (1047, 500)],
    "Chimes":   [(1319, 90), (1568, 90), (2093, 150),
                 (1568, 90), (2093, 200)],
    "Calm": [(392, 300), (440, 300), (523, 300), (587, 650)],
}
DEFAULT_SOUND = "Melody"
ALARM_AUTO_STOP_SEC = 30  # alarm auto-stops if not stopped manually

R = 140  # dial radius

UI_FONT = ("Segoe UI", 10)
MONO_BIG = ("Consolas", 34, "bold")
MONO_MED = ("Consolas", 16)


def mk_button(parent, text, command, primary=False):
    """Flat Telegram-style button."""
    return tk.Button(
        parent, text=text, command=command, relief="flat", bd=0,
        font=UI_FONT, padx=14, pady=6, cursor="hand2",
        bg=ACCENT if primary else SURFACE,
        fg=TEXT if primary else ACCENT_L,
        activebackground=ACCENT_D if primary else "#122337",
        activeforeground=TEXT,
    )


class ScrollableFrame(tk.Frame):
    """Vertically scrollable area (canvas + scrollbar) for the Timer tab."""

    def __init__(self, parent):
        super().__init__(parent, bg=BG)
        self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0, bd=0)
        self.vsb = tk.Scrollbar(self, orient="vertical",
                                command=self.canvas.yview,
                                bg=SURFACE, troughcolor=BG,
                                activebackground=ACCENT,
                                elementborderwidth=0, highlightthickness=0)
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.vsb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=BG)
        self._inner_id = self.canvas.create_window(
            (0, 0), window=self.inner, anchor="nw")
        self.inner.bind(
            "<Configure>",
            lambda e: self.canvas.configure(
                scrollregion=self.canvas.bbox("all")))
        self.canvas.bind(
            "<Configure>",
            lambda e: self.canvas.itemconfigure(self._inner_id, width=e.width))
        self.canvas.bind_all("<MouseWheel>", self._on_wheel)

    def _on_wheel(self, event):
        """Scroll only when the cursor is over this area."""
        try:
            w = self.winfo_containing(event.x_root, event.y_root)
        except Exception:
            return
        node = w
        while node is not None:
            if node is self:
                self.canvas.yview_scroll(int(-event.delta / 120), "units")
                return
            node = getattr(node, "master", None)


class TimerCard(tk.Frame):
    """Independent timer: its own name, time, sound and volume.

    The name lives only in memory (until the app closes);
    the time, sound and volume are persisted in settings.
    """

    def __init__(self, app, cfg):
        super().__init__(app.timer_scroll.inner, bg=BG,
                         highlightthickness=1, highlightbackground=LINE)
        self.app = app
        self.pack(fill="x", padx=2, pady=6)
        self.id = int(cfg.get("id", 1))

        sound = str(cfg.get("sound", DEFAULT_SOUND))
        if sound not in SOUNDS:
            sound = DEFAULT_SOUND

        # --- name (temporary) + delete button ---
        head = tk.Frame(self, bg=BG)
        head.pack(fill="x", padx=10, pady=(8, 2))
        tk.Label(head, text="Name:", bg=BG, fg=MUTED,
                 font=UI_FONT).pack(side="left")
        self.name_var = tk.StringVar()
        tk.Entry(head, textvariable=self.name_var, width=18,
                 justify="center", bg=SURFACE, fg=TEXT,
                 insertbackground=TEXT, relief="flat", font=UI_FONT, bd=0,
                 highlightthickness=1, highlightbackground=LINE,
                 highlightcolor=ACCENT_L).pack(side="left", padx=(6, 0),
                                               ipady=2)
        self.name_var.trace_add("write", lambda *_: self.refresh_name())
        tk.Button(head, text="×", command=self.delete_card, relief="flat",
                  bd=0, font=("Segoe UI", 12, "bold"), bg=BG, fg=DANGER,
                  activebackground=BG, activeforeground=DANGER,
                  cursor="hand2").pack(side="right")
        self.name_label = tk.Label(self, text="", bg=BG, fg=ACCENT_L,
                                   font=UI_FONT)
        self.name_label.pack(pady=(0, 2))

        # --- time ---
        row = tk.Frame(self, bg=BG)
        row.pack(pady=2)
        self.t_h = tk.StringVar(value=str(cfg.get("h", "0")))
        self.t_m = tk.StringVar(value=str(cfg.get("m", "5")))
        self.t_s = tk.StringVar(value=str(cfg.get("s", "0")))
        for label, var in (("H", self.t_h), ("M", self.t_m), ("S", self.t_s)):
            col = tk.Frame(row, bg=BG)
            col.pack(side="left", padx=5)
            tk.Label(col, text=label, bg=BG, fg=MUTED,
                     font=UI_FONT).pack()
            tk.Entry(col, textvariable=var, width=4, justify="center",
                     bg=SURFACE, fg=TEXT, insertbackground=TEXT,
                     relief="flat", font=("Consolas", 13), bd=0,
                     highlightthickness=1, highlightbackground=LINE,
                     highlightcolor=ACCENT_L).pack(ipady=2)
            var.trace_add("write", lambda *_: self.app._save_timers())
        self.display = tk.Label(row, text="00:00:00", bg=BG, fg=MUTED,
                                font=("Consolas", 20, "bold"))
        self.display.pack(side="left", padx=12)

        # --- buttons ---
        btns = tk.Frame(self, bg=BG)
        btns.pack(pady=4)
        mk_button(btns, "Start", self.start, primary=True).pack(
            side="left", padx=3)
        mk_button(btns, "Pause", self.pause).pack(side="left", padx=3)
        mk_button(btns, "Reset", self.reset).pack(side="left", padx=3)
        stop = mk_button(btns, "Stop sound", self.stop_sound)
        stop.configure(fg=DANGER)
        stop.pack(side="left", padx=3)

        # --- own sound and own volume ---
        vrow = tk.Frame(self, bg=BG)
        vrow.pack(pady=(2, 8))
        tk.Label(vrow, text="Sound:", bg=BG, fg=MUTED,
                 font=UI_FONT).pack(side="left", padx=(0, 4))
        self.sound_var = tk.StringVar(value=sound)
        menu = tk.OptionMenu(vrow, self.sound_var, *SOUNDS,
                             command=self.on_sound_change)
        menu.configure(bg=SURFACE, fg=TEXT, activebackground=SELECT,
                       activeforeground=TEXT, relief="flat", bd=0,
                       font=UI_FONT, highlightthickness=1,
                       highlightbackground=LINE, cursor="hand2")
        menu["menu"].configure(bg=SURFACE, fg=TEXT, activebackground=SELECT,
                               activeforeground=TEXT, font=UI_FONT, bd=0)
        menu.pack(side="left", padx=(0, 12))
        tk.Label(vrow, text="Volume:", bg=BG, fg=MUTED,
                 font=UI_FONT).pack(side="left", padx=(0, 6))
        self.volume_var = tk.IntVar(
            value=max(0, min(100, int(cfg.get("volume", 70)))))
        self.vol_scale = ttk.Scale(vrow, from_=0, to=100,
                                   variable=self.volume_var,
                                   command=self.on_volume_change,
                                   style="Vol.Horizontal.TScale", length=100)
        self.vol_scale.pack(side="left")
        self.vol_label = tk.Label(vrow, text="%d%%" % self.volume_var.get(),
                                  bg=BG, fg=ACCENT_L, font=UI_FONT, width=4)
        self.vol_label.pack(side="left", padx=(6, 0))

        self.remaining = 0
        self.state = "idle"   # idle / running / paused / finished
        self.alarm_on = False
        self._alarm_started = 0.0   # when ringing started (for 30 s auto-stop)
        self._flash_on = False

    # ----- behavior -----
    def parse(self):
        try:
            h = max(0, int(self.t_h.get() or 0))
            m = max(0, int(self.t_m.get() or 0))
            s = max(0, int(self.t_s.get() or 0))
        except ValueError:
            return None
        return h * 3600 + m * 60 + s

    def start(self):
        if self.state == "paused":
            self.state = "running"
            self.refresh_name()
            return
        total = self.parse()
        if not total:
            self._set_text("00:00:00", MUTED)
            return
        self.remaining = total
        self.stop_sound()
        self.state = "running"
        self.refresh_name()

    def pause(self):
        if self.state in ("running", "finished"):
            self.state = "paused"
            # pause also stops the sound if the timer is ringing
            self.stop_sound()
            self.refresh_name()

    def reset(self):
        self.state = "idle"
        self.remaining = 0
        self.stop_sound()
        self.refresh_name()
        self._set_text("00:00:00", MUTED)

    def stop_sound(self):
        if self.alarm_on:
            self.alarm_on = False
            self.app._update_alarm_mix()

    def tick(self):
        if self.state == "running":
            self.remaining -= 1
            if self.remaining <= 0:
                self.remaining = 0
                self.state = "finished"
                self.alarm_on = True
                self._alarm_started = time.time()
                self.refresh_name()
                self.app._update_alarm_mix()
        elif self.alarm_on and \
                time.time() - self._alarm_started >= ALARM_AUTO_STOP_SEC:
            # auto-stop if not stopped manually
            self.stop_sound()
        self._show()

    def _show(self):
        t = max(0, self.remaining)
        txt = "%02d:%02d:%02d" % (t // 3600, (t % 3600) // 60, t % 60)
        if self.state == "finished":
            self._flash_on = not self._flash_on
            self._set_text(txt, DANGER if self._flash_on else TEXT)
        elif self.state == "running":
            self._set_text(txt, TEXT)
        else:
            self._set_text(txt, MUTED)

    def _set_text(self, txt, color):
        self.display.configure(text=txt, foreground=color)

    def refresh_name(self):
        """The name shows only while the timer is not idle (not persisted)."""
        name = self.name_var.get().strip()
        if name and self.state != "idle":
            self.name_label.configure(text="▶ " + name)
        else:
            self.name_label.configure(text="")

    def on_volume_change(self, _val=None):
        self.vol_label.configure(text="%d%%" % self.volume_var.get())
        self.app._save_timers()
        if self.alarm_on:
            self.app._update_alarm_mix()

    def on_sound_change(self, _name=None):
        self.app._save_timers()
        if self.alarm_on:
            self.app._update_alarm_mix()

    def export_cfg(self):
        return {"id": self.id,
                "h": self.t_h.get(), "m": self.t_m.get(),
                "s": self.t_s.get(),
                "sound": self.sound_var.get(),
                "volume": self.volume_var.get()}

    def delete_card(self):
        self.app.remove_timer(self)


class App:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Clock • Timer • Stopwatch")
        self.root.configure(bg=BG)
        self.root.resizable(False, False)

        self.style = ttk.Style(self.root)
        style = self.style
        style.theme_use("clam")
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure("TNotebook.Tab", background=SURFACE2,
                        foreground=MUTED, padding=(14, 8), font=UI_FONT)
        style.map("TNotebook.Tab",
                  background=[("selected", SELECT)],
                  foreground=[("selected", TEXT)])

        self.nb = ttk.Notebook(self.root)
        self.nb.pack(fill="both", expand=True)

        self._build_clock_tab()
        self._build_timer_tab()
        self._build_stopwatch_tab()

        self._tick_clock()
        self._tick_timer()
        self._tick_stopwatch()

    # ---------- Settings (stored next to the script) ----------
    SETTINGS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                 "timer_settings.json")

    def _load_settings(self):
        try:
            with open(self.SETTINGS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    # ---------- Analog clock ----------
    def _build_clock_tab(self):
        frame = tk.Frame(self.nb, bg=BG)
        self.nb.add(frame, text="Clock")

        self.clock_canvas = tk.Canvas(frame, width=320, height=320,
                                     bg=BG, highlightthickness=1,
                                     highlightbackground=LINE,
                                     highlightcolor=ACCENT_L)
        self.clock_canvas.pack(padx=10, pady=10)
        self._draw_dial()

        self.digital_var = tk.StringVar(value="")
        self.date_var = tk.StringVar(value="")
        tk.Label(frame, textvariable=self.digital_var, bg=BG, fg=TEXT,
                 font=MONO_MED).pack()
        tk.Label(frame, textvariable=self.date_var, bg=BG, fg=MUTED,
                 font=UI_FONT).pack(pady=(0, 10))

    def _draw_dial(self):
        c = self.clock_canvas
        cx, cy = 160, 160
        c.create_oval(cx - R, cy - R, cx + R, cy + R,
                      outline=LINE, width=4, fill=SURFACE)
        for i in range(60):
            ang = math.radians(i * 6)
            inner = 1 if i % 5 == 0 else 8
            x1 = cx + (R - inner) * math.sin(ang)
            y1 = cy - (R - inner) * math.cos(ang)
            x2 = cx + R * math.sin(ang)
            y2 = cy - R * math.cos(ang)
            c.create_line(x1, y1, x2, y2,
                          fill="#4a6fa5" if i % 5 == 0 else "#2b4a6b",
                          width=3 if i % 5 == 0 else 1)
        for h in range(1, 13):
            ang = math.radians(h * 30)
            tx = cx + (R - 22) * math.sin(ang)
            ty = cy - (R - 22) * math.cos(ang)
            c.create_text(tx, ty, text=str(h), font=("Arial", 13, "bold"),
                          fill="#e6f1ff")
        c.create_oval(cx - 10, cy - 10, cx + 10, cy + 10, fill=HUB_F,
                      outline=HUB_O, width=2)

    def _tick_clock(self):
        c = self.clock_canvas
        cx, cy = 160, 160
        now = time.localtime()
        ms_frac = time.time() % 1  # smooth hand movement
        h, m, s = now.tm_hour % 12, now.tm_min, now.tm_sec
        sec_ang = math.radians((s + ms_frac) * 6)
        min_ang = math.radians((m + (s + ms_frac) / 60.0) * 6)
        hr_ang = math.radians((h + m / 60.0) * 30)
        c.delete("hand")

        def hand(ang, length, width, color):
            x = cx + length * math.sin(ang)
            y = cy - length * math.cos(ang)
            c.create_line(cx, cy, x, y, width=width, fill=color,
                          capstyle="round", tags="hand")

        hand(hr_ang, int(R * 0.55), 8, HOUR_C)
        hand(min_ang, int(R * 0.78), 5, MIN_C)
        hand(sec_ang, R - 12, 2, SEC_C)
        self.digital_var.set("%02d:%02d:%02d" % (now.tm_hour, now.tm_min,
                                                 now.tm_sec))
        self.date_var.set(time.strftime("%d.%m.%Y", now))
        self.root.after(100, self._tick_clock)

    # ---------- Timers (many, each with own settings) ----------
    def _build_timer_tab(self):
        frame = tk.Frame(self.nb, bg=BG)
        self.nb.add(frame, text="Timer")

        top = tk.Frame(frame, bg=BG)
        top.pack(fill="x", padx=8, pady=(8, 4))
        mk_button(top, "+ Add timer", self.add_timer,
                  primary=True).pack(side="left")

        self.style.configure("Vol.Horizontal.TScale", background=BG,
                             troughcolor=SURFACE, bordercolor=LINE)

        self.timer_scroll = ScrollableFrame(frame)
        self.timer_scroll.pack(fill="both", expand=True, padx=(8, 0),
                               pady=(0, 8))

        self.timers = []
        for cfg in self._load_timer_cfgs():
            self.timers.append(TimerCard(self, cfg))
        if not self.timers:
            self.timers.append(TimerCard(self, {"id": 1}))

    def _load_timer_cfgs(self):
        """Timer list from file; migrates the legacy single-timer format."""
        data = self._load_settings()
        cfgs = data.get("timers")
        if isinstance(cfgs, list) and cfgs:
            return [c for c in cfgs if isinstance(c, dict)]
        return [{"id": 1,
                 "volume": int(data.get("timer_volume", 70)),
                 "sound": str(data.get("timer_sound", DEFAULT_SOUND))}]

    def _save_timers(self):
        try:
            data = {"timers": [t.export_cfg() for t in self.timers]}
            with open(self.SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
        except Exception:
            pass

    def add_timer(self):
        new_id = max([t.id for t in self.timers], default=0) + 1
        self.timers.append(TimerCard(self, {"id": new_id}))
        self._save_timers()

    def remove_timer(self, card):
        if card in self.timers:
            self.timers.remove(card)
        card.destroy()
        self._update_alarm_mix()
        self._save_timers()

    def _tick_timer(self):
        for t in self.timers:
            t.tick()
        self.root.after(1000, self._tick_timer)

    # ---------- Alarm mix (all ringing timers at once) ----------
    def _update_alarm_mix(self):
        if winsound is None:
            return
        ringers = [t for t in self.timers if t.alarm_on]
        if not ringers:
            try:
                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                pass
            return
        path = os.path.join(tempfile.gettempdir(), "timer_alarm_mix.wav")
        self._write_mix_wav(path, ringers)
        try:
            winsound.PlaySound(path, winsound.SND_FILENAME |
                               winsound.SND_ASYNC | winsound.SND_LOOP)
        except Exception:
            pass

    @staticmethod
    def _write_mix_wav(path, ringers):
        """Mixes the melodies of all ringing timers into one looping WAV."""
        sr = 22050
        melodies = []
        for t in ringers:
            notes = SOUNDS.get(t.sound_var.get(), SOUNDS[DEFAULT_SOUND])
            vol = t.volume_var.get() / 100.0
            samples = []
            for freq, dur_ms in notes:
                n = int(sr * dur_ms / 1000.0)
                for i in range(n):
                    tt = i / sr
                    # soft start/end to avoid clicks
                    env = min(1.0, i / 200.0, (n - i) / 200.0)
                    samples.append(math.sin(2 * math.pi * freq * tt)
                                   * vol * env)
            melodies.append(samples)
        loop_len = max(len(m) for m in melodies)
        filled = []
        for m in melodies:
            out = []
            while len(out) < loop_len:
                out.extend(m)
            filled.append(out[:loop_len])
        frames = bytearray()
        fade = 200
        for i in range(loop_len):
            v = sum(f[i] for f in filled)
            env = min(1.0, i / fade, (loop_len - i) / fade)
            frames += struct.pack("<h", int(max(-1.0, min(1.0, v * env))
                                            * 32767))
        with wave.open(path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes(bytes(frames))

    # ---------- Stopwatch ----------
    def _build_stopwatch_tab(self):
        frame = tk.Frame(self.nb, bg=BG)
        self.nb.add(frame, text="Stopwatch")

        self.sw_display = tk.Label(frame, text="00:00:00.00", bg=BG,
                                   fg=TEXT, font=MONO_BIG)
        self.sw_display.pack(pady=15)

        btns = tk.Frame(frame, bg=BG)
        btns.pack(pady=5)
        mk_button(btns, "Start", self.sw_start, primary=True).pack(
            side="left", padx=4)
        mk_button(btns, "Pause", self.sw_pause).pack(side="left", padx=4)
        mk_button(btns, "Lap", self.sw_lap).pack(side="left", padx=4)
        mk_button(btns, "Reset", self.sw_reset).pack(side="left", padx=4)

        box = tk.Frame(frame, bg=BG)
        box.pack(fill="both", expand=True, padx=15, pady=5)
        self.sw_list = tk.Listbox(
            box, height=8, bg=SURFACE, fg=TEXT, selectbackground=SELECT,
            selectforeground=TEXT, relief="flat", bd=0, font=("Consolas", 10),
            highlightthickness=1, highlightbackground=LINE,
            highlightcolor=ACCENT_L, activestyle="none")
        self.sw_list.pack(side="left", fill="both", expand=True)
        scrollbar = tk.Scrollbar(box, command=self.sw_list.yview,
                                 bg=SURFACE, troughcolor=BG,
                                 activebackground=ACCENT,
                                 elementborderwidth=0,
                                 highlightthickness=0)
        scrollbar.pack(side="right", fill="y")
        self.sw_list.configure(yscrollcommand=scrollbar.set)

        self.sw_running = False
        self.sw_elapsed = 0.0     # accumulated time
        self.sw_start_ts = 0.0
        self.sw_last_lap = 0.0

    def sw_start(self):
        if not self.sw_running:
            self.sw_start_ts = time.perf_counter()
            self.sw_running = True

    def sw_pause(self):
        if self.sw_running:
            self.sw_elapsed += time.perf_counter() - self.sw_start_ts
            self.sw_running = False

    def sw_lap(self):
        total = self._current_sw_time()
        self.sw_last_lap = total
        self.sw_list.insert(
            "end", "Lap %2d: %s" % (self.sw_list.size() + 1,
                                     self._fmt_sw(total)),
        )
        self.sw_list.yview_moveto(1.0)

    def sw_reset(self):
        self.sw_running = False
        self.sw_elapsed = 0.0
        self.sw_last_lap = 0.0
        self.sw_list.delete(0, "end")
        self.sw_display.configure(text="00:00:00.00", foreground=TEXT)

    def _current_sw_time(self):
        if self.sw_running:
            return self.sw_elapsed + (time.perf_counter() - self.sw_start_ts)
        return self.sw_elapsed

    @staticmethod
    def _fmt_sw(t):
        ms = int(t * 100)
        return "%02d:%02d:%02d.%02d" % (ms // 360000,
                                        (ms // 6000) % 60,
                                        (ms // 100) % 60,
                                        ms % 100)

    def _tick_stopwatch(self):
        if self.sw_running:
            self.sw_display.configure(
                text=self._fmt_sw(self._current_sw_time()),
                foreground=ACCENT_L)  # #9db4ff while running
        self.root.after(50, self._tick_stopwatch)

    def run(self):
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.mainloop()

    def _on_close(self):
        for t in getattr(self, "timers", []):
            t.alarm_on = False
        if winsound is not None:
            try:
                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                pass
        self.root.destroy()


if __name__ == "__main__":
    App().run()
