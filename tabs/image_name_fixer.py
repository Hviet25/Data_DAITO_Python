import os
import re
import csv
import uuid
import threading
import datetime
import pandas as pd
import customtkinter as ctk
from pathlib import Path
from tkinter import filedialog, messagebox

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff"}
SUFFIX_RE = re.compile(r"^(.+)_(\d+)$")


# ---------------------------------------------------------------- core logic
# Correct naming: main picture = "CODE.ext", sub pictures = "CODE_1.ext", "CODE_2.ext", ...
# Broken naming:  main picture = "CODE_1.ext", subs = "CODE_2.ext", "CODE_3.ext", ...

def list_images(folder):
    return sorted(
        (p for p in Path(folder).iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS),
        key=lambda p: p.name.lower(),
    )


def group_images(files):
    """Group the images of ONE folder by product code -> {key: {"base": str, "items": [(idx, Path)]}}.
    idx 0 = file named exactly CODE (a main picture). A stem like "ABC_2024" counts as a code of its
    own (not "ABC" #2024) when another file "ABC_2024_<n>" exists next to it."""
    parents = set()
    for f in files:
        m = SUFFIX_RE.match(f.stem)
        if m:
            parents.add(m.group(1).lower())

    groups = {}
    for f in files:
        m = SUFFIX_RE.match(f.stem)
        if m and f.stem.lower() not in parents:
            base, idx = m.group(1), int(m.group(2))
        else:
            base, idx = f.stem, 0
        g = groups.setdefault(base.lower(), {"base": base, "items": []})
        g["items"].append((idx, f))

    for g in groups.values():
        g["items"].sort(key=lambda it: (it[0], it[1].suffix.lower()))
    return groups


def plan_folder(folder):
    """Return (groups, renames, conflicts) for one folder.
    renames = [(src Path, dst Path)]; a group is only renumbered when it has NO main picture:
    its lowest-numbered file becomes CODE, the next ones CODE_1, CODE_2, ... (gaps are closed)."""
    files = list_images(folder)
    groups = group_images(files)
    existing = {f.name.lower() for f in files}
    renames, conflicts = [], []

    for g in groups.values():
        if any(idx == 0 for idx, _ in g["items"]):
            continue  # main picture already present -> naming is correct
        base = g["base"]
        moves = []
        for i, (_, src) in enumerate(g["items"]):
            new_stem = base if i == 0 else f"{base}_{i}"
            dst = src.with_name(new_stem + src.suffix)
            if dst.name != src.name:
                moves.append((src, dst))
        sources = {s.name.lower() for s, _ in moves}
        blocked = [d.name for _, d in moves if d.name.lower() in existing and d.name.lower() not in sources]
        if blocked:
            conflicts.append((base, blocked))
        else:
            renames.extend(moves)
    return groups, renames, conflicts


def safe_rename(pairs):
    """Rename [(src, dst)] in two phases (src -> temp -> dst) so swaps/shifts never collide.
    Rolls back everything already moved if any step fails. Returns the pairs actually applied."""
    temps = []
    try:
        for src, dst in pairs:
            tmp = src.with_name(f"__rename_{uuid.uuid4().hex[:8]}_{src.name}")
            os.rename(src, tmp)
            temps.append((src, tmp, dst))
        done = []
        for src, tmp, dst in temps:
            os.rename(tmp, dst)
            done.append((src, tmp, dst))
        return [(s, d) for s, _, d in done]
    except Exception:
        # roll back: files already at dst go back to src, files still at tmp go back to src
        for src, tmp, dst in temps:
            for cur in (dst, tmp):
                if cur.exists() and not src.exists():
                    try:
                        os.rename(cur, src)
                    except OSError:
                        pass
                    break
        raise


def iter_folders(root, recursive):
    if not recursive:
        yield Path(root)
        return
    for dirpath, _, _ in os.walk(root):
        yield Path(dirpath)


# ---------------------------------------------------------------- UI
class ImageNameFixerTab(ctk.CTkFrame):

    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)
        self.last_applied = []  # [(original Path, new Path)] for undo

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 6))
        ctk.CTkLabel(header, text="Image Name Fixer",
                     font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(header,
                     text="Chuẩn tên: hình chính = MÃ, hình phụ = MÃ_1, MÃ_2, ...  "
                          "Nhóm nào thiếu hình chính (MÃ_1, MÃ_2, ...) sẽ được dời số: MÃ_1 → MÃ, MÃ_2 → MÃ_1, ...",
                     font=ctk.CTkFont(family="Segoe UI", size=13), text_color="gray60",
                     wraplength=900, justify="left").pack(anchor="w", pady=(2, 0))

        card = ctk.CTkFrame(self, corner_radius=12)
        card.grid(row=1, column=0, sticky="ew", padx=24, pady=8)
        card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(card, text="Thư mục hình ảnh:", font=ctk.CTkFont(size=13, weight="bold")
                     ).grid(row=0, column=0, padx=(20, 10), pady=(18, 8), sticky="w")
        self.entry_folder = ctk.CTkEntry(card, placeholder_text="Chọn thư mục chứa ảnh...", height=38, corner_radius=8)
        self.entry_folder.grid(row=0, column=1, padx=10, pady=(18, 8), sticky="ew")
        ctk.CTkButton(card, text="Duyệt...", width=90, height=38, corner_radius=8,
                      command=self.browse_folder).grid(row=0, column=2, padx=(10, 20), pady=(18, 8))

        self.var_recursive = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(card, text="Bao gồm thư mục con", variable=self.var_recursive
                        ).grid(row=1, column=1, padx=10, pady=(0, 8), sticky="w")

        actions = ctk.CTkFrame(card, fg_color="transparent")
        actions.grid(row=2, column=0, columnspan=3, sticky="ew", padx=20, pady=(4, 18))
        btn_font = ctk.CTkFont(family="Segoe UI", size=13, weight="bold")
        self.btn_scan = ctk.CTkButton(actions, text="1. Quét & Xem trước", height=40, width=170, corner_radius=8,
                                      font=btn_font, command=lambda: self.run_async(self.do_scan))
        self.btn_scan.pack(side="left", padx=(0, 10))
        self.btn_apply = ctk.CTkButton(actions, text="2. Đổi tên", height=40, width=140, corner_radius=8,
                                       font=btn_font, fg_color="#10b981", hover_color="#059669",
                                       command=self.confirm_apply)
        self.btn_apply.pack(side="left", padx=(0, 10))
        self.btn_undo = ctk.CTkButton(actions, text="Hoàn tác", height=40, width=110, corner_radius=8,
                                      font=btn_font, fg_color="gray45", hover_color="gray35",
                                      state="disabled", command=self.confirm_undo)
        self.btn_undo.pack(side="left", padx=(0, 10))
        self.btn_extract = ctk.CTkButton(actions, text="Xuất tên hình chính", height=40, width=180, corner_radius=8,
                                         font=btn_font, fg_color="#6366f1", hover_color="#4f46e5",
                                         command=lambda: self.run_async(self.do_extract))
        self.btn_extract.pack(side="right")

        stats = ctk.CTkFrame(self, corner_radius=12)
        stats.grid(row=2, column=0, sticky="ew", padx=24, pady=6)
        for i in range(4):
            stats.grid_columnconfigure(i, weight=1)
        self.lbl_images = self.stat_box(stats, "Tổng ảnh", 0)
        self.lbl_codes = self.stat_box(stats, "Số mã (hình chính)", 1)
        self.lbl_wrong = self.stat_box(stats, "Mã sai tên", 2)
        self.lbl_files = self.stat_box(stats, "File cần đổi tên", 3)

        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.grid(row=3, column=0, sticky="nsew", padx=24, pady=(6, 10))
        bottom.grid_columnconfigure(0, weight=3)
        bottom.grid_columnconfigure(1, weight=2)
        bottom.grid_rowconfigure(0, weight=1)

        log_card = ctk.CTkFrame(bottom, corner_radius=12)
        log_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        log_card.grid_columnconfigure(0, weight=1)
        log_card.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(log_card, text="Nhật ký / Xem trước đổi tên:", font=ctk.CTkFont(weight="bold")
                     ).grid(row=0, column=0, padx=15, pady=(10, 5), sticky="w")
        self.txt_log = ctk.CTkTextbox(log_card, corner_radius=8, border_width=1, border_color="gray30",
                                      font=ctk.CTkFont(family="Consolas", size=12))
        self.txt_log.grid(row=1, column=0, padx=15, pady=(0, 15), sticky="nsew")

        main_card = ctk.CTkFrame(bottom, corner_radius=12)
        main_card.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        main_card.grid_columnconfigure(0, weight=1)
        main_card.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(main_card, text="Tên hình chính:", font=ctk.CTkFont(weight="bold")
                     ).grid(row=0, column=0, padx=15, pady=(10, 5), sticky="w")
        ctk.CTkButton(main_card, text="Copy", width=70, height=28, corner_radius=6,
                      command=self.copy_main_names).grid(row=0, column=1, padx=15, pady=(10, 5), sticky="e")
        self.txt_main = ctk.CTkTextbox(main_card, corner_radius=8, border_width=1, border_color="gray30",
                                       font=ctk.CTkFont(family="Consolas", size=12))
        self.txt_main.grid(row=1, column=0, columnspan=2, padx=15, pady=(0, 15), sticky="nsew")


    # ------------------------------------------------------------ helpers
    def stat_box(self, parent, title, col):
        frame = ctk.CTkFrame(parent, fg_color=("gray85", "gray20"), corner_radius=8)
        frame.grid(row=0, column=col, padx=8, pady=10, sticky="ew")
        ctk.CTkLabel(frame, text=title, text_color="gray60", font=ctk.CTkFont(size=11)).pack(pady=(6, 0))
        lbl = ctk.CTkLabel(frame, text="0", font=ctk.CTkFont(size=16, weight="bold"))
        lbl.pack(pady=(0, 6))
        return lbl

    def browse_folder(self):
        folder = filedialog.askdirectory()
        if folder:
            self.entry_folder.delete(0, "end")
            self.entry_folder.insert(0, folder)
            self.ui(self.clear_log)

    def get_folder(self):
        folder = self.entry_folder.get().strip()
        if not os.path.isdir(folder):
            messagebox.showerror("Lỗi", "Vui lòng chọn đúng thư mục hình ảnh!")
            return None
        return folder

    def ui(self, fn, *args):
        self.after(0, lambda: fn(*args))

    def log(self, text):
        self.ui(self._log, text)

    def _log(self, text):
        self.txt_log.insert("end", text + "\n")
        self.txt_log.see("end")

    def clear_log(self):
        self.txt_log.delete("1.0", "end")

    def set_stats(self, images, codes, wrong, files):
        self.lbl_images.configure(text=str(images))
        self.lbl_codes.configure(text=str(codes))
        self.lbl_wrong.configure(text=str(wrong))
        self.lbl_files.configure(text=str(files))

    def set_busy(self, busy):
        state = "disabled" if busy else "normal"
        for b in (self.btn_scan, self.btn_apply, self.btn_extract):
            b.configure(state=state)
        self.btn_undo.configure(state="disabled" if busy or not self.last_applied else "normal")

    def run_async(self, job, *args):
        folder = self.get_folder()
        if not folder:
            return
        self.clear_log()
        self.set_busy(True)

        def worker():
            try:
                job(folder, *args)
            except Exception as e:
                err = f"{type(e).__name__}: {e}"
                self.log(f"Lỗi: {err}")
                self.ui(messagebox.showerror, "Lỗi", err)
            finally:
                self.ui(self.set_busy, False)

        threading.Thread(target=worker, daemon=True).start()

    def build_plan(self, folder):
        """Plan every folder; returns (total_images, total_codes, per_folder list)."""
        total_images = total_codes = 0
        per_folder = []
        for d in iter_folders(folder, self.var_recursive.get()):
            groups, renames, conflicts = plan_folder(d)
            if not groups:
                continue
            total_images += sum(len(g["items"]) for g in groups.values())
            total_codes += len(groups)
            per_folder.append((d, groups, renames, conflicts))
        return total_images, total_codes, per_folder

    def rel(self, root, path):
        try:
            r = os.path.relpath(path, root)
            return "" if r == "." else r
        except ValueError:
            return str(path)

    # ------------------------------------------------------------ scan / preview
    def do_scan(self, folder):
        images, codes, per_folder = self.build_plan(folder)
        wrong = files = 0
        self.log("========== XEM TRƯỚC ĐỔI TÊN ==========")
        for d, groups, renames, conflicts in per_folder:
            if not renames and not conflicts:
                continue
            sub = self.rel(folder, d)
            if sub:
                self.log(f"\n[{sub}]")
            wrong_bases = {g["base"] for g in groups.values() if not any(i == 0 for i, _ in g["items"])}
            wrong += len(wrong_bases)
            files += len(renames)
            for src, dst in renames:
                self.log(f"  {src.name}  →  {dst.name}")
            for base, blocked in conflicts:
                self.log(f"  ⚠ BỎ QUA mã {base}: tên đích đã tồn tại ({', '.join(blocked)})")
        if files == 0:
            self.log("Tất cả hình đã đúng chuẩn tên. Không cần đổi gì.")
        else:
            self.log(f"\n→ {wrong} mã sai tên, {files} file sẽ được đổi. Bấm \"2. Đổi tên\" để thực hiện.")
        self.ui(self.set_stats, images, codes, wrong, files)

    # ------------------------------------------------------------ rename
    def confirm_apply(self):
        folder = self.get_folder()
        if not folder:
            return
        _, _, per_folder = self.build_plan(folder)
        count = sum(len(r) for _, _, r, _ in per_folder)
        if count == 0:
            messagebox.showinfo("Thông báo", "Tất cả hình đã đúng chuẩn tên. Không cần đổi gì.")
            return
        if messagebox.askyesno("Xác nhận", f"Đổi tên {count} file?\n(Có thể Hoàn tác sau khi đổi.)"):
            self.run_async(self.do_apply)

    def do_apply(self, folder):
        images, codes, per_folder = self.build_plan(folder)
        applied, failed = [], []
        for d, _, renames, conflicts in per_folder:
            if not renames:
                continue
            try:
                applied.extend(safe_rename(renames))
            except Exception as e:
                failed.append((d, f"{type(e).__name__}: {e}"))
            for base, blocked in conflicts:
                self.log(f"⚠ BỎ QUA mã {base}: tên đích đã tồn tại ({', '.join(blocked)})")

        self.last_applied = applied
        self.log("========== ĐÃ ĐỔI TÊN ==========")
        for src, dst in applied:
            self.log(f"  {self.rel(folder, src)}  →  {dst.name}")
        for d, err in failed:
            self.log(f"✖ Lỗi tại thư mục {d} (đã khôi phục thư mục này): {err}")

        log_path = None
        if applied:
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            log_path = Path(folder) / f"rename_log_{stamp}.csv"
            try:
                with open(log_path, "w", newline="", encoding="utf-8-sig") as fh:
                    w = csv.writer(fh)
                    w.writerow(["Tên cũ", "Tên mới"])
                    for src, dst in applied:
                        w.writerow([str(src), str(dst)])
                self.log(f"\nĐã lưu nhật ký đổi tên: {log_path.name}")
            except OSError as e:
                self.log(f"\nKhông lưu được file nhật ký: {e}")

        self.log(f"\n→ Đã đổi tên {len(applied)} file.")
        self.ui(self.set_stats, images, codes, 0, 0)
        msg = f"Đã đổi tên {len(applied)} file."
        if failed:
            self.ui(messagebox.showwarning, "Hoàn tất (có lỗi)", msg + f"\n{len(failed)} thư mục bị lỗi — xem nhật ký.")
        else:
            self.ui(messagebox.showinfo, "Thành công", msg)

    # ------------------------------------------------------------ undo
    def confirm_undo(self):
        if not self.last_applied:
            return
        if messagebox.askyesno("Hoàn tác", f"Khôi phục {len(self.last_applied)} file về tên cũ?"):
            self.run_async(self.do_undo)

    def do_undo(self, folder):
        pairs = [(new, old) for old, new in self.last_applied]
        missing = [p for p, _ in pairs if not p.exists()]
        if missing:
            raise FileNotFoundError(f"{len(missing)} file đã bị đổi/xóa sau đó, ví dụ: {missing[0].name}")
        safe_rename(pairs)
        self.log(f"Đã khôi phục {len(pairs)} file về tên cũ.")
        self.last_applied = []
        self.ui(messagebox.showinfo, "Hoàn tác", f"Đã khôi phục {len(pairs)} file.")

    # ------------------------------------------------------------ extract main names
    def do_extract(self, folder):
        recursive = self.var_recursive.get()
        _, _, per_folder = self.build_plan(folder)
        rows, names, not_fixed = [], [], 0
        for d, groups, _, _ in per_folder:
            sub = self.rel(folder, d)
            for g in sorted(groups.values(), key=lambda g: g["base"].lower()):
                main_file = next((f for i, f in g["items"] if i == 0), None)
                if main_file is None:
                    not_fixed += 1
                row = {
                    "Tên hình chính": g["base"],
                    "File hình chính hiện tại": (main_file or g["items"][0][1]).name,
                    "Số hình phụ": len(g["items"]) - 1,
                    "Đúng chuẩn tên": "OK" if main_file else "Chưa",
                }
                if recursive:
                    row = {"Thư mục": sub, **row}
                rows.append(row)
                names.append(g["base"])

        def show():
            self.txt_main.delete("1.0", "end")
            self.txt_main.insert("1.0", "\n".join(names))
        self.ui(show)

        if not rows:
            self.log("Không tìm thấy hình nào trong thư mục.")
            return

        out = Path(folder) / "main_images.xlsx"
        try:
            pd.DataFrame(rows).to_excel(out, index=False)
        except PermissionError:
            raise PermissionError(f"Không thể ghi {out.name}. Hãy đóng file này nếu đang mở.")

        self.log(f"Đã tìm thấy {len(names)} hình chính.")
        if not_fixed:
            self.log(f"⚠ {not_fixed} mã chưa đúng chuẩn tên (hình chính đang là MÃ_1...). "
                     f"Tên ở danh sách là tên ĐÚNG; bấm \"2. Đổi tên\" để sửa file.")
        self.log(f"Đã lưu danh sách: {out.name}")
        self.ui(messagebox.showinfo, "Thành công", f"Đã xuất {len(names)} tên hình chính vào {out.name}")

    def copy_main_names(self):
        text = self.txt_main.get("1.0", "end").strip()
        if text:
            self.clipboard_clear()
            self.clipboard_append(text)
