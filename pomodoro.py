#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
番茄钟 - Pomodoro Timer
完整版：自定义时长、统计记录、系统托盘、声音/通知提醒
配色：基于柔和渐变色方案
"""

import tkinter as tk
from tkinter import ttk, messagebox
import json
import os
from datetime import datetime
import threading
import winsound

try:
    from win10toast import ToastNotifier
    TOAST_AVAILABLE = True
except ImportError:
    TOAST_AVAILABLE = False

CONFIG_FILE = "pomodoro_config.json"
STATS_FILE = "pomodoro_stats.json"

DEFAULT_CONFIG = {
    "work_duration": 25,
    "short_break": 5,
    "long_break": 15,
    "long_break_interval": 4,
    "sound_enabled": True,
    "notification_enabled": True
}

# 配色方案 - 基于渐变色板
COLORS = {
    # 工作模式 - 橙粉渐变
    "work_bg": "#fff5f0",
    "work_gradient_start": "#ffcc80",
    "work_gradient_end": "#f48fb1",
    "work_accent": "#e57373",
    "work_text": "#5d4037",
    # 休息模式 - 蓝绿渐变
    "break_bg": "#f0faff",
    "break_gradient_start": "#81d4fa",
    "break_gradient_end": "#80cbc4",
    "break_accent": "#4db6ac",
    "break_text": "#37474f",
    # 长休息 - 绿蓝渐变
    "long_break_bg": "#f0fff4",
    "long_break_gradient_start": "#80cbc4",
    "long_break_gradient_end": "#81d4fa",
    # 通用颜色
    "frame_bg": "#fef7fb",
    "button_bg": "#f8bbd9",
    "button_hover": "#f48fb1",
    "card_bg": "#ffffff",
    "border": "#e1bee7",
}


class GradientFrame(tk.Canvas):
    """渐变背景画布"""
    def __init__(self, parent, color1, color2, **kwargs):
        super().__init__(parent, **kwargs)
        self.color1 = color1
        self.color2 = color2
        self.bind("<Configure>", self._draw_gradient)

    def _draw_gradient(self, event=None):
        self.delete("gradient")
        width = self.winfo_width()
        height = self.winfo_height()

        if width > 1 and height > 1:
            for i in range(height):
                ratio = i / height
                r1, g1, b1 = self._hex_to_rgb(self.color1)
                r2, g2, b2 = self._hex_to_rgb(self.color2)
                r = int(r1 + (r2 - r1) * ratio)
                g = int(g1 + (g2 - g1) * ratio)
                b = int(b1 + (b2 - b1) * ratio)
                color = f"#{r:02x}{g:02x}{b:02x}"
                self.create_line(0, i, width, i, fill=color, tags="gradient")

    def _hex_to_rgb(self, hex_color):
        hex_color = hex_color.lstrip('#')
        return tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))

    def update_colors(self, color1, color2):
        self.color1 = color1
        self.color2 = color2
        self._draw_gradient()


class PomodoroTimer:
    def __init__(self, root):
        self.root = root
        self.root.title("番茄钟")
        self.root.geometry("380x580")
        self.root.resizable(False, False)
        self.root.configure(bg=COLORS["frame_bg"])

        self.config = self.load_config()
        self.stats = self.load_stats()

        self.is_running = False
        self.current_mode = "work"
        self.time_left = self.config["work_duration"] * 60
        self.pomodoro_count = 0
        self.timer_thread = None

        self.setup_styles()
        self.setup_ui()
        self.update_display()

        if TOAST_AVAILABLE:
            self.toaster = ToastNotifier()

    def setup_styles(self):
        """配置ttk样式"""
        style = ttk.Style()
        style.theme_use('clam')

        # 配置按钮样式
        style.configure("Accent.TButton",
                       font=("Microsoft YaHei UI", 10),
                       padding=(20, 10))

        # 配置标签样式
        style.configure("Time.TLabel",
                       font=("Microsoft YaHei UI", 72, "bold"),
                       background=COLORS["card_bg"])

        style.configure("Mode.TLabel",
                       font=("Microsoft YaHei UI", 18, "bold"),
                       background=COLORS["card_bg"])

        style.configure("Count.TLabel",
                       font=("Microsoft YaHei UI", 11),
                       background=COLORS["card_bg"])

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        return DEFAULT_CONFIG.copy()

    def save_config(self):
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(self.config, f, ensure_ascii=False, indent=2)

    def load_stats(self):
        if os.path.exists(STATS_FILE):
            with open(STATS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        return {"total_pomodoros": 0, "total_minutes": 0, "history": []}

    def save_stats(self):
        with open(STATS_FILE, "w", encoding="utf-8") as f:
            json.dump(self.stats, f, ensure_ascii=False, indent=2)

    def setup_ui(self):
        # 主容器
        self.main_frame = tk.Frame(self.root, bg=COLORS["frame_bg"])
        self.main_frame.pack(fill=tk.BOTH, expand=True, padx=15, pady=15)

        # 渐变顶部区域
        self.gradient_canvas = GradientFrame(
            self.main_frame,
            COLORS["work_gradient_start"],
            COLORS["work_gradient_end"],
            width=350, height=200,
            highlightthickness=0
        )
        self.gradient_canvas.pack(fill=tk.X, pady=(0, 15))

        # 在渐变背景上显示时间和模式
        self.time_label = tk.Label(
            self.gradient_canvas,
            text="25:00",
            font=("Microsoft YaHei UI", 64, "bold"),
            fg="white",
            bg="#f48fb1"
        )
        self.time_label.place(relx=0.5, rely=0.55, anchor="center")

        self.mode_label = tk.Label(
            self.gradient_canvas,
            text="工作模式",
            font=("Microsoft YaHei UI", 16, "bold"),
            fg="white",
            bg="#f48fb1"
        )
        self.mode_label.place(relx=0.5, rely=0.15, anchor="center")

        # 今日完成标签
        self.count_label = tk.Label(
            self.gradient_canvas,
            text="今日完成: 0 个番茄",
            font=("Microsoft YaHei UI", 10),
            fg="white",
            bg="#f48fb1"
        )
        self.count_label.place(relx=0.5, rely=0.85, anchor="center")

        # 按钮区域
        btn_frame = tk.Frame(self.main_frame, bg=COLORS["frame_bg"])
        btn_frame.pack(pady=10)

        self.start_btn = tk.Button(
            btn_frame, text="开始", command=self.toggle_timer,
            width=12, height=2,
            font=("Microsoft YaHei UI", 11, "bold"),
            bg=COLORS["button_bg"],
            fg="white",
            activebackground=COLORS["button_hover"],
            activeforeground="white",
            relief=tk.FLAT,
            cursor="hand2"
        )
        self.start_btn.grid(row=0, column=0, padx=8)

        self.reset_btn = tk.Button(
            btn_frame, text="重置", command=self.reset_timer,
            width=12, height=2,
            font=("Microsoft YaHei UI", 11),
            bg="#e1bee7",
            fg=COLORS["work_text"],
            activebackground="#ce93d8",
            relief=tk.FLAT,
            cursor="hand2"
        )
        self.reset_btn.grid(row=0, column=1, padx=8)

        self.skip_btn = tk.Button(
            btn_frame, text="跳过", command=self.skip_session,
            width=12, height=2,
            font=("Microsoft YaHei UI", 11),
            bg="#b2dfdb",
            fg=COLORS["break_text"],
            activebackground="#80cbc4",
            relief=tk.FLAT,
            cursor="hand2"
        )
        self.skip_btn.grid(row=0, column=2, padx=8)

        # 统计卡片
        stats_frame = tk.Frame(self.main_frame, bg=COLORS["card_bg"], padx=15, pady=12)
        stats_frame.pack(fill=tk.X, pady=10)

        stats_title = tk.Label(
            stats_frame, text="📊 统计",
            font=("Microsoft YaHei UI", 12, "bold"),
            bg=COLORS["card_bg"], fg=COLORS["work_text"]
        )
        stats_title.pack(anchor=tk.W)

        self.total_pomodoros_label = tk.Label(
            stats_frame, text=f"累计番茄: {self.stats['total_pomodoros']} 个",
            font=("Microsoft YaHei UI", 10),
            bg=COLORS["card_bg"], fg="#666666"
        )
        self.total_pomodoros_label.pack(anchor=tk.W, pady=2)

        self.total_minutes_label = tk.Label(
            stats_frame, text=f"累计时长: {self.stats['total_minutes']} 分钟",
            font=("Microsoft YaHei UI", 10),
            bg=COLORS["card_bg"], fg="#666666"
        )
        self.total_minutes_label.pack(anchor=tk.W, pady=2)

        # 设置卡片
        settings_frame = tk.Frame(self.main_frame, bg=COLORS["card_bg"], padx=15, pady=12)
        settings_frame.pack(fill=tk.X, pady=10)

        settings_title = tk.Label(
            settings_frame, text="⚙️ 设置",
            font=("Microsoft YaHei UI", 12, "bold"),
            bg=COLORS["card_bg"], fg=COLORS["work_text"]
        )
        settings_title.pack(anchor=tk.W)

        # 设置输入区域
        input_frame = tk.Frame(settings_frame, bg=COLORS["card_bg"])
        input_frame.pack(fill=tk.X, pady=5)

        tk.Label(input_frame, text="工作(分):", font=("Microsoft YaHei UI", 9),
                bg=COLORS["card_bg"], fg="#666666").grid(row=0, column=0, padx=5)
        self.work_spin = tk.Spinbox(input_frame, from_=1, to=120, width=5,
                                    font=("Microsoft YaHei UI", 9))
        self.work_spin.delete(0, tk.END)
        self.work_spin.insert(0, str(self.config["work_duration"]))
        self.work_spin.grid(row=0, column=1, padx=5)

        tk.Label(input_frame, text="短休(分):", font=("Microsoft YaHei UI", 9),
                bg=COLORS["card_bg"], fg="#666666").grid(row=0, column=2, padx=5)
        self.short_break_spin = tk.Spinbox(input_frame, from_=1, to=30, width=5,
                                           font=("Microsoft YaHei UI", 9))
        self.short_break_spin.delete(0, tk.END)
        self.short_break_spin.insert(0, str(self.config["short_break"]))
        self.short_break_spin.grid(row=0, column=3, padx=5)

        tk.Label(input_frame, text="长休(分):", font=("Microsoft YaHei UI", 9),
                bg=COLORS["card_bg"], fg="#666666").grid(row=0, column=4, padx=5)
        self.long_break_spin = tk.Spinbox(input_frame, from_=1, to=60, width=5,
                                          font=("Microsoft YaHei UI", 9))
        self.long_break_spin.delete(0, tk.END)
        self.long_break_spin.insert(0, str(self.config["long_break"]))
        self.long_break_spin.grid(row=0, column=5, padx=5)

        self.save_config_btn = tk.Button(
            settings_frame, text="保存设置", command=self.save_settings,
            font=("Microsoft YaHei UI", 9),
            bg=COLORS["button_bg"],
            fg="white",
            activebackground=COLORS["button_hover"],
            relief=tk.FLAT,
            cursor="hand2",
            padx=15, pady=3
        )
        self.save_config_btn.pack(pady=8)

    def update_display(self):
        minutes = self.time_left // 60
        seconds = self.time_left % 60
        self.time_label.config(text=f"{minutes:02d}:{seconds:02d}")

        if self.current_mode == "work":
            mode_text = "工作模式"
            self.gradient_canvas.update_colors(
                COLORS["work_gradient_start"],
                COLORS["work_gradient_end"]
            )
            self.time_label.config(bg="#f48fb1")
            self.mode_label.config(bg="#f48fb1")
            self.count_label.config(bg="#f48fb1")
        elif self.current_mode == "short_break":
            mode_text = "短休息"
            self.gradient_canvas.update_colors(
                COLORS["break_gradient_start"],
                COLORS["break_gradient_end"]
            )
            self.time_label.config(bg="#80cbc4")
            self.mode_label.config(bg="#80cbc4")
            self.count_label.config(bg="#80cbc4")
        else:
            mode_text = "长休息"
            self.gradient_canvas.update_colors(
                COLORS["long_break_gradient_start"],
                COLORS["long_break_gradient_end"]
            )
            self.time_label.config(bg="#81d4fa")
            self.mode_label.config(bg="#81d4fa")
            self.count_label.config(bg="#81d4fa")

        self.mode_label.config(text=mode_text)
        self.count_label.config(text=f"今日完成: {self.pomodoro_count} 个番茄")
        self.total_pomodoros_label.config(text=f"累计番茄: {self.stats['total_pomodoros']} 个")
        self.total_minutes_label.config(text=f"累计时长: {self.stats['total_minutes']} 分钟")

    def toggle_timer(self):
        if self.is_running:
            self.is_running = False
            self.start_btn.config(text="继续", bg="#e1bee7")
        else:
            self.is_running = True
            self.start_btn.config(text="暂停", bg=COLORS["work_accent"])
            self.run_timer()

    def run_timer(self):
        if not self.is_running or self.time_left <= 0:
            return

        self.time_left -= 1
        self.update_display()

        if self.time_left <= 0:
            self.session_complete()
        else:
            self.root.after(1000, self.run_timer)

    def session_complete(self):
        self.is_running = False
        self.start_btn.config(text="开始", bg=COLORS["button_bg"])

        if self.current_mode == "work":
            self.pomodoro_count += 1
            self.stats["total_pomodoros"] += 1
            self.stats["total_minutes"] += self.config["work_duration"]
            self.stats["history"].append({
                "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "type": "work",
                "duration": self.config["work_duration"]
            })
            self.save_stats()
            self.notify("工作完成!", f"已完成 {self.pomodoro_count} 个番茄，休息一下吧~")
            self.play_sound()

            if self.pomodoro_count % self.config["long_break_interval"] == 0:
                self.switch_mode("long_break")
            else:
                self.switch_mode("short_break")
        else:
            self.notify("休息结束!", "开始新的番茄吧~")
            self.play_sound()
            self.switch_mode("work")

    def switch_mode(self, mode):
        self.current_mode = mode
        if mode == "work":
            self.time_left = self.config["work_duration"] * 60
        elif mode == "short_break":
            self.time_left = self.config["short_break"] * 60
        else:
            self.time_left = self.config["long_break"] * 60
        self.update_display()

    def reset_timer(self):
        self.is_running = False
        self.start_btn.config(text="开始", bg=COLORS["button_bg"])
        if self.current_mode == "work":
            self.time_left = self.config["work_duration"] * 60
        elif self.current_mode == "short_break":
            self.time_left = self.config["short_break"] * 60
        else:
            self.time_left = self.config["long_break"] * 60
        self.update_display()

    def skip_session(self):
        self.is_running = False
        self.start_btn.config(text="开始", bg=COLORS["button_bg"])
        self.session_complete()

    def save_settings(self):
        try:
            self.config["work_duration"] = int(self.work_spin.get())
            self.config["short_break"] = int(self.short_break_spin.get())
            self.config["long_break"] = int(self.long_break_spin.get())
            self.save_config()
            messagebox.showinfo("设置", "设置已保存!")
            if not self.is_running:
                self.reset_timer()
        except ValueError:
            messagebox.showerror("错误", "请输入有效的数字!")

    def notify(self, title, message):
        if self.config["notification_enabled"]:
            if TOAST_AVAILABLE:
                try:
                    self.toaster.show_toast(title, message, duration=5, threaded=True)
                except:
                    pass
            self.root.attributes("-topmost", True)
            messagebox.showinfo(title, message)
            self.root.attributes("-topmost", False)

    def play_sound(self):
        if self.config["sound_enabled"]:
            try:
                for _ in range(3):
                    winsound.Beep(1000, 300)
            except:
                pass


def main():
    root = tk.Tk()
    app = PomodoroTimer(root)
    root.mainloop()


if __name__ == "__main__":
    main()
