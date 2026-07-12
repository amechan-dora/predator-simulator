"""プレデターシミュレーター GUI (tkinter)"""

import os
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from typing import List, Tuple

from config import GameConfig
from simulator import EnhancedSugorokuSimulation


DEFAULT_TRIALS = 10000
DEFAULT_OUTPUT_DIR_NAME = "output"
PROGRESS_THROTTLE_MS = 100  # プログレスバー更新の最小間隔


class CutoffRuleRow:
    """足切りルール1行分のウィジェット"""

    def __init__(self, parent, step: int, battle: int, on_delete):
        self.frame = ttk.Frame(parent)
        self.step_var = tk.IntVar(value=step)
        self.battle_var = tk.IntVar(value=battle)

        ttk.Label(self.frame, text="マス目").grid(row=0, column=0, padx=(0, 4))
        ttk.Spinbox(self.frame, from_=1, to=28, width=5, textvariable=self.step_var).grid(row=0, column=1, padx=(0, 12))
        ttk.Label(self.frame, text="最低バトル数").grid(row=0, column=2, padx=(0, 4))
        ttk.Spinbox(self.frame, from_=0, to=45, width=5, textvariable=self.battle_var).grid(row=0, column=3, padx=(0, 12))
        ttk.Button(self.frame, text="削除", command=lambda: on_delete(self)).grid(row=0, column=4)

    def grid(self, **kwargs):
        self.frame.grid(**kwargs)

    def destroy(self):
        self.frame.destroy()

    def get_rule(self) -> Tuple[int, int]:
        return (self.step_var.get(), self.battle_var.get())


class SimulatorGUI:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("プレデターシミュレーター")
        self.root.geometry("640x620")

        self.mode_var = tk.IntVar(value=1)
        self.count_var = tk.IntVar(value=DEFAULT_TRIALS)
        self.cutoff_enabled_var = tk.BooleanVar(value=True)
        # exe実行時は exe と同じディレクトリ、py直接実行時は gui.py と同じディレクトリの output/ をデフォルトに
        if getattr(sys, 'frozen', False):
            base_dir = os.path.dirname(sys.executable)
        else:
            base_dir = os.path.dirname(os.path.abspath(__file__))
        default_output = os.path.join(base_dir, DEFAULT_OUTPUT_DIR_NAME)
        self.output_dir_var = tk.StringVar(value=default_output)

        self.cutoff_rows: List[CutoffRuleRow] = []
        self.worker_thread = None
        self.stop_event = threading.Event()
        self.last_progress_update = 0.0

        self._build_ui()

    def _build_ui(self):
        pad = {"padx": 10, "pady": 6}

        # モード選択
        mode_frame = ttk.LabelFrame(self.root, text="実行モード")
        mode_frame.pack(fill="x", **pad)
        ttk.Radiobutton(mode_frame, text="回数指定（N回シミュレーション）", variable=self.mode_var, value=1).pack(anchor="w", padx=8, pady=2)
        ttk.Radiobutton(mode_frame, text="成功回数指定（N回成功するまで）", variable=self.mode_var, value=2).pack(anchor="w", padx=8, pady=2)

        # 回数入力
        count_frame = ttk.Frame(self.root)
        count_frame.pack(fill="x", **pad)
        ttk.Label(count_frame, text="回数:").pack(side="left")
        ttk.Spinbox(count_frame, from_=1, to=10_000_000, increment=1000, width=12, textvariable=self.count_var).pack(side="left", padx=(6, 0))
        ttk.Label(count_frame, text="（モード1=試行回数 / モード2=目標成功回数）", foreground="#666").pack(side="left", padx=(8, 0))

        # 足切り設定
        cutoff_frame = ttk.LabelFrame(self.root, text="足切り設定")
        cutoff_frame.pack(fill="x", **pad)

        top = ttk.Frame(cutoff_frame)
        top.pack(fill="x", padx=8, pady=4)
        ttk.Checkbutton(top, text="足切りを有効にする", variable=self.cutoff_enabled_var, command=self._toggle_cutoff_ui).pack(side="left")
        ttk.Button(top, text="＋ ルール追加", command=lambda: self._add_cutoff_row(4, 8)).pack(side="right")

        self.cutoff_list_frame = ttk.Frame(cutoff_frame)
        self.cutoff_list_frame.pack(fill="x", padx=8, pady=(0, 6))

        for step, battle in GameConfig.CUTOFF_RULES:
            self._add_cutoff_row(step, battle)

        # 出力先
        out_frame = ttk.LabelFrame(self.root, text="出力先フォルダ")
        out_frame.pack(fill="x", **pad)
        row = ttk.Frame(out_frame)
        row.pack(fill="x", padx=8, pady=6)
        ttk.Entry(row, textvariable=self.output_dir_var).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="参照...", command=self._browse_output).pack(side="left", padx=(6, 0))

        # 実行
        run_frame = ttk.Frame(self.root)
        run_frame.pack(fill="x", **pad)
        self.run_button = ttk.Button(run_frame, text="シミュレーション実行", command=self._on_run)
        self.run_button.pack(side="left")
        self.stop_button = ttk.Button(run_frame, text="強制終了", command=self._on_stop, state="disabled")
        self.stop_button.pack(side="left", padx=(8, 0))
        self.status_label = ttk.Label(run_frame, text="待機中", foreground="#444")
        self.status_label.pack(side="left", padx=(12, 0))

        self.progress = ttk.Progressbar(self.root, mode="determinate")
        self.progress.pack(fill="x", padx=10, pady=(0, 6))

        # 結果サマリ
        result_frame = ttk.LabelFrame(self.root, text="結果")
        result_frame.pack(fill="both", expand=True, **pad)
        self.result_text = tk.Text(result_frame, height=10, wrap="word", state="disabled")
        self.result_text.pack(fill="both", expand=True, padx=8, pady=6)

    def _toggle_cutoff_ui(self):
        state = "normal" if self.cutoff_enabled_var.get() else "disabled"
        for row in self.cutoff_rows:
            for child in row.frame.winfo_children():
                try:
                    child.configure(state=state)
                except tk.TclError:
                    pass

    def _add_cutoff_row(self, step: int, battle: int):
        row = CutoffRuleRow(self.cutoff_list_frame, step, battle, self._delete_cutoff_row)
        row.grid(row=len(self.cutoff_rows), column=0, sticky="w", pady=2)
        self.cutoff_rows.append(row)
        self._toggle_cutoff_ui()

    def _delete_cutoff_row(self, row: CutoffRuleRow):
        row.destroy()
        self.cutoff_rows.remove(row)
        for i, r in enumerate(self.cutoff_rows):
            r.grid(row=i, column=0, sticky="w", pady=2)

    def _browse_output(self):
        d = filedialog.askdirectory(initialdir=self.output_dir_var.get() or os.getcwd())
        if d:
            self.output_dir_var.set(d)

    def _append_result(self, text: str):
        self.result_text.configure(state="normal")
        self.result_text.insert("end", text + "\n")
        self.result_text.see("end")
        self.result_text.configure(state="disabled")

    def _on_run(self):
        if self.worker_thread is not None and self.worker_thread.is_alive():
            return

        try:
            count = int(self.count_var.get())
        except (tk.TclError, ValueError):
            messagebox.showerror("入力エラー", "回数が不正です")
            return
        if count <= 0:
            messagebox.showerror("入力エラー", "回数は正の整数で入力してください")
            return

        output_dir = self.output_dir_var.get().strip()
        if not output_dir:
            messagebox.showerror("入力エラー", "出力先フォルダを指定してください")
            return
        os.makedirs(output_dir, exist_ok=True)

        if self.cutoff_enabled_var.get():
            rules = [r.get_rule() for r in self.cutoff_rows]
            rules = [(s, b) for s, b in rules if s > 0]
            rules.sort()
        else:
            rules = []
        GameConfig.CUTOFF_RULES = rules

        mode = self.mode_var.get()
        self.stop_event.clear()
        self.run_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self.progress.configure(value=0, maximum=count)
        self.status_label.configure(text="実行中...")
        self._append_result(f"=== 実行開始: モード{mode} / 回数{count:,} / 足切り{rules if rules else 'なし'} ===")

        self.worker_thread = threading.Thread(
            target=self._run_simulation, args=(mode, count, output_dir), daemon=True
        )
        self.worker_thread.start()

    def _on_stop(self):
        if self.worker_thread is None or not self.worker_thread.is_alive():
            return
        self.stop_event.set()
        self.stop_button.configure(state="disabled")
        self.status_label.configure(text="中断中...")
        self._append_result("-- 強制終了ボタンが押されました。現在の試行終了後に停止します --")

    def _run_simulation(self, mode: int, count: int, output_dir: str):
        prev_cwd = os.getcwd()
        try:
            os.chdir(output_dir)
            sim = EnhancedSugorokuSimulation()

            if mode == 1:
                result = sim.run_simulation_by_trials(count, progress_callback=self._progress_cb, stop_event=self.stop_event)
            else:
                result = sim.run_simulation_by_successes(count, progress_callback=self._progress_cb, stop_event=self.stop_event)

            probability, results, paths, node_types_records, expected_values_records, path_details_records, first_node_decisions, success_times = result
            aborted = self.stop_event.is_set()
            if results:
                sim.analyze_results(
                    results, paths, node_types_records, expected_values_records,
                    path_details_records, first_node_decisions, success_times,
                )
                sim.emit_html_report(results, success_times=success_times)
            self.root.after(0, lambda: self._on_done(probability, results, success_times, output_dir, aborted))
        except Exception as e:
            err = str(e)
            self.root.after(0, lambda: self._on_error(err))
        finally:
            os.chdir(prev_cwd)

    def _progress_cb(self, current: int, total: int):
        now = time.monotonic()
        if now - self.last_progress_update < PROGRESS_THROTTLE_MS / 1000.0 and current != total:
            return
        self.last_progress_update = now
        self.root.after(0, lambda: self._update_progress(current, total))

    def _update_progress(self, current: int, total: int):
        self.progress.configure(value=current, maximum=total)
        pct = (current / total * 100) if total else 0
        self.status_label.configure(text=f"実行中 {current:,}/{total:,} ({pct:.1f}%)")

    def _on_done(self, probability: float, results: list, success_times: list, output_dir: str, aborted: bool = False):
        self.run_button.configure(state="normal")
        self.stop_button.configure(state="disabled")
        self.status_label.configure(text="中断完了" if aborted else "完了")
        self.progress.configure(value=self.progress["maximum"])
        if aborted:
            self._append_result("-- 中断されました。途中までの結果で出力しています --")
        n = len(results)
        avg = (sum(results) / n) if n else 0
        success = sum(1 for r in results if r >= GameConfig.FIXED_THRESHOLD)
        self._append_result(
            f"成功率: {probability:.4%}  有効試行: {n:,}  成功数: {success:,}  平均バトル数: {avg:.2f}"
        )
        if success_times:
            times_min = [t / 60.0 for t in success_times]
            avg_t = sum(times_min) / len(times_min)
            line = f"クリアまでの平均時間: {avg_t:.1f} 分"
            if len(times_min) > 1:
                line += f"  (最短 {min(times_min):.1f} / 最長 {max(times_min):.1f})"
            self._append_result(line)
        self._append_result(f"出力先: {output_dir}\n")

    def _on_error(self, err: str):
        self.run_button.configure(state="normal")
        self.stop_button.configure(state="disabled")
        self.status_label.configure(text="エラー")
        self._append_result(f"[エラー] {err}")
        messagebox.showerror("実行エラー", err)


def main():
    root = tk.Tk()
    SimulatorGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
