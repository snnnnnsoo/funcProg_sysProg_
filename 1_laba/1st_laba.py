import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import Image, ImageTk
import numpy as np
import tifffile as tiff
import cv2
import os
import tempfile
import threading
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
import sys
import shutil
import multiprocessing

sys.setrecursionlimit(2000)


def analyze_comet_shape_and_brightness(contour, gray):
    if len(contour) < 5:
        return False
    try:
        x, y, w, h = cv2.boundingRect(contour)
        area = cv2.contourArea(contour)
        if w * h > 0:
            solidity = area / (w * h)
            if solidity > 0.9:
                return False
        if len(contour) < 5:
            return False
        try:
            ellipse = cv2.fitEllipse(contour)
            (center, axes, orientation) = ellipse
            major_axis = max(axes)
            minor_axis = min(axes)
            aspect_ratio = major_axis / minor_axis if minor_axis > 0 else 100
        except:
            aspect_ratio = max(w, h) / min(w, h) if min(w, h) > 0 else 100
        if aspect_ratio < 1.15:
            return False

        mask = np.zeros_like(gray, dtype=np.uint8)
        cv2.drawContours(mask, [contour], 0, 255, -1)
        M = cv2.moments(contour)
        if M["m00"] == 0:
            return False
        full_roi = gray[y:y+h, x:x+w].copy()
        full_mask_area = mask[y:y+h, x:x+w].copy()
        if full_roi.size == 0 or np.sum(full_mask_area) == 0:
            return False
        max_val, _, _, max_loc_relative = cv2.minMaxLoc(full_roi, mask=full_mask_area)
        is_horizontal = w >= h
        if is_horizontal:
            half_w = w // 2
            is_max_in_left = max_loc_relative[0] < half_w
            if is_max_in_left:
                head_roi, tail_roi = full_roi[:, :half_w], full_roi[:, half_w:]
                head_mask_area, tail_mask_area = full_mask_area[:, :half_w], full_mask_area[:, half_w:]
            else:
                head_roi, tail_roi = full_roi[:, half_w:], full_roi[:, :half_w]
                head_mask_area, tail_mask_area = full_mask_area[:, half_w:], full_mask_area[:, :half_w]
        else:
            half_h = h // 2
            is_max_in_top = max_loc_relative[1] < half_h
            if is_max_in_top:
                head_roi, tail_roi = full_roi[:half_h, :], full_roi[half_h:, :]
                head_mask_area, tail_mask_area = full_mask_area[:half_h, :], full_mask_area[half_h:, :]
            else:
                head_roi, tail_roi = full_roi[half_h:, :], full_roi[:half_h, :]
                head_mask_area, tail_mask_area = full_mask_area[half_h:, :], full_mask_area[:half_h, :]
        if head_roi.size == 0 or tail_roi.size == 0 or np.sum(head_mask_area) == 0 or np.sum(tail_mask_area) == 0:
            return False
        head_pixels = head_roi[head_mask_area > 0]
        tail_pixels = tail_roi[tail_mask_area > 0]
        mean_head = np.mean(head_pixels) if head_pixels.size > 0 else 0
        mean_tail = np.mean(tail_pixels) if tail_pixels.size > 0 else 0
        if mean_head / (mean_tail + 1e-5) > 1.15:
            return True
        return False
    except Exception:
        return 'star'


def classify_region_improved(mean_intensity, area, gray, max_intensity=None, is_comet=False, aspect_ratio=1.0):
    if is_comet:
        return 'comet'
    try:
        if max_intensity is None:
            max_intensity = np.max(gray) if np.max(gray) > 0 else 255
        global_mean = np.mean(gray)
        brightness_factor = mean_intensity / (global_mean + 1e-5)
        peak_factor = max_intensity / (mean_intensity + 1e-5)
        if area >= 1500 and brightness_factor < 1.5 and peak_factor < 1.3:
            return 'galaxy'
        if area >= 50 and aspect_ratio >= 2.0:
            if brightness_factor >= 1.0:
                return 'comet'
            else:
                return 'star'
        if area >= 150 and brightness_factor >= 2.5:
            if aspect_ratio < 1.3:
                return 'planet'
            return 'star'
        if area >= 50:
            if peak_factor < 1.3:
                if brightness_factor >= 1.0:
                    return 'galaxy'
                if area >= 300 and brightness_factor >= 0.8:
                    return 'galaxy'
        if (area < 100 and brightness_factor >= 1.5) or (brightness_factor >= 1.5 and (peak_factor >= 2.0 or aspect_ratio >= 1.3)):
            return 'star'
        if area >= 150 and area < 500 and brightness_factor >= 1.5:
            if peak_factor < 2.0 and aspect_ratio < 1.3:
                return 'planet'
            else:
                return 'star'
        if area >= 500:
            if brightness_factor >= 1.2:
                if peak_factor < 1.5:
                    return 'galaxy'
                else:
                    return 'star'
            else:
                return 'star'
        return 'star'
    except Exception:
        return 'star'


def enhanced_object_detection(gray):
    try:
        background = cv2.GaussianBlur(gray, (101, 101), 0)
        corrected = cv2.subtract(gray, background)
        corrected = cv2.normalize(corrected, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
        clahe = cv2.createCLAHE(clipLimit=4.0, tileGridSize=(8, 8))
        enhanced_gray = clahe.apply(corrected)
        _, otsu_mask = cv2.threshold(enhanced_gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        _, lower_mask = cv2.threshold(enhanced_gray, 10, 255, cv2.THRESH_BINARY)
        _, strict_mask = cv2.threshold(corrected, 100, 255, cv2.THRESH_BINARY)
        _, soft_corrected_mask = cv2.threshold(corrected, 5, 255, cv2.THRESH_BINARY)
        combined_mask = cv2.bitwise_or(otsu_mask, lower_mask)
        combined_mask = cv2.bitwise_or(combined_mask, strict_mask)
        final_mask = cv2.bitwise_or(combined_mask, soft_corrected_mask)
        kernel = np.ones((3, 3), np.uint8)
        cleaned_mask = cv2.morphologyEx(final_mask, cv2.MORPH_OPEN, kernel)
        cleaned_mask = cv2.morphologyEx(cleaned_mask, cv2.MORPH_CLOSE, kernel)
        processed_mask = np.zeros_like(cleaned_mask)
        num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(cleaned_mask)
        MIN_AREA = 10
        for i in range(1, num_labels):
            area = stats[i, cv2.CC_STAT_AREA]
            if area >= MIN_AREA:
                processed_mask[labels == i] = 255
        return processed_mask
    except Exception:
        _, fallback_mask = cv2.threshold(gray, 10, 255, cv2.THRESH_BINARY)
        return fallback_mask


def analyze_tile(tile_data):
    i, j, tile, tile_h, tile_w, outdir = tile_data
    tile_dir = os.path.join(outdir, f'tile_{i}_{j}')
    os.makedirs(tile_dir, exist_ok=True)
    tile_path = os.path.join(tile_dir, f'tile_{i}_{j}.png')

    results = []
    if tile.size == 0:
        return []
    gray = cv2.cvtColor(tile, cv2.COLOR_BGR2GRAY)
    final_mask = enhanced_object_detection(gray)
    contours, _ = cv2.findContours(final_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    color_dict = {'star': (0, 0, 255), 'planet': (0, 255, 0), 'comet': (255, 165, 0), 'galaxy': (0, 255, 255)}

    for contour in contours:
        area = cv2.contourArea(contour)
        if area < 5:
            continue
        x, y, w, h = cv2.boundingRect(contour)
        roi = gray[y:y+h, x:x+w]
        if roi.size == 0:
            continue
        mean_intensity = np.mean(roi)
        max_intensity = np.max(roi)
        aspect_ratio = 1.0
        if len(contour) >= 5:
            try:
                ellipse = cv2.fitEllipse(contour)
                major_axis = max(ellipse[1])
                minor_axis = min(ellipse[1])
                aspect_ratio = major_axis / minor_axis if minor_axis > 0 else 100
            except:
                aspect_ratio = max(w, h) / min(w, h) if min(w, h) > 0 else 100
        is_comet = False
        if area > 30 and len(contour) >= 5:
            is_comet = analyze_comet_shape_and_brightness(contour, gray)
        cls = classify_region_improved(mean_intensity, area, gray, max_intensity, is_comet, aspect_ratio)
        color = color_dict.get(cls, (255, 255, 255))
        cv2.rectangle(tile, (x, y), (x + w, y + h), color, 2)
        cv2.putText(tile, cls, (x, max(10, y-5)), cv2.FONT_HERSHEY_SIMPLEX, 0.4, color, 1)
    cv2.imwrite(tile_path, tile)
    return results


def _stitch_image(n_tiles, h, w, tile_h, tile_w, outdir):
    stitched = np.zeros((h, w, 3), dtype=np.uint8)
    for i in range(n_tiles):
        for j in range(n_tiles):
            tile_path = os.path.join(outdir, f'tile_{i}_{j}', f'tile_{i}_{j}.png')
            if os.path.exists(tile_path):
                tile_img = cv2.imread(tile_path)
                if tile_img is not None:
                    y0, x0 = i * tile_h, j * tile_w
                    y1, x1 = min((i + 1) * tile_h, h), min((j + 1) * tile_w, w)
                    stitched[y0:y1, x0:x1] = cv2.resize(tile_img, (x1-x0, y1-y0))
    return stitched


# ==============================================================================
# 🖼️ ГРАФИЧЕСКИЙ ИНТЕРФЕЙС
# ==============================================================================

class AstroAnalyzerGUI:
    def __init__(self, root):
        self.root = root
        self.root.title('Astro Image Analyzer – Crops Fix')

        base_dir = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.dirname(os.path.abspath(__file__))
        default_save_path = os.path.join(base_dir, 'AstroAnalyzer_Output')

        tk.Label(root, text='Path to image:').pack()
        self.path_entry = tk.Entry(root, width=60)
        self.path_entry.pack()
        tk.Button(root, text='Browse', command=self.browse_file).pack()

        tk.Label(root, text='Save output in (nasa_tiff_out will be created here):').pack()
        self.save_path_entry = tk.Entry(root, width=60)
        self.save_path_entry.insert(0, default_save_path)
        tk.Button(root, text='Browse', command=self.browse_save_path).pack()

        tk.Label(root, text='Number of crops per side:').pack()
        self.n_tiles_entry = tk.Entry(root, width=10)
        self.n_tiles_entry.insert(0, '4')
        self.n_tiles_entry.pack()

        tk.Button(root, text='Process (Parallel)', command=self.on_ok).pack()

        self.img_canvas = tk.Canvas(root, width=800, height=600, bg='grey')
        self.img_canvas.pack()

        self.status_var = tk.StringVar(value='Ready')
        tk.Label(root, textvariable=self.status_var).pack()

        tk.Button(root, text='Open Report', command=self.open_report).pack()

    def browse_file(self):
        path = filedialog.askopenfilename(filetypes=[("Images", "*.tif *.tiff *.jpg *.jpeg *.png"), ("All files", "*")])
        if path:
            self.path_entry.delete(0, tk.END)
            self.path_entry.insert(0, path)

    def browse_save_path(self):
        path = filedialog.askdirectory(initialdir=self.save_path_entry.get())
        if path:
            self.save_path_entry.delete(0, tk.END)
            self.save_path_entry.insert(0, path)

    def on_ok(self):
        if not self.path_entry.get() or not self.save_path_entry.get():
            messagebox.showerror("Error", "Please fill all fields")
            return
        threading.Thread(target=self._process_image_internal, daemon=True).start()

    def _process_image_internal(self):
        img_path = self.path_entry.get()
        base_save_path = self.save_path_entry.get()
        n_tiles = int(self.n_tiles_entry.get())
        temp_dir = None

        try:
            os.makedirs(base_save_path, exist_ok=True)
            save_path = os.path.join(base_save_path, 'nasa_tiff_out')

            # --- 🧹 Очистка старой папки crops ---
            base_dir = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.dirname(os.path.abspath(__file__))
            crops_dir = os.path.join(base_dir, 'crops')
            if os.path.exists(crops_dir):
                shutil.rmtree(crops_dir)
            os.makedirs(crops_dir, exist_ok=True)

            self.status_var.set('Loading image...')
            img = cv2.imread(img_path) if not img_path.lower().endswith(('.tif', '.tiff')) else cv2.cvtColor(tiff.imread(img_path), cv2.COLOR_RGB2BGR)
            h, w = img.shape[:2]
            tile_h, tile_w = h // n_tiles, w // n_tiles
            tile_data = []
            for i in range(n_tiles):
                for j in range(n_tiles):
                    y0, x0 = i * tile_h, j * tile_w
                    y1, x1 = (i+1)*tile_h if i < n_tiles-1 else h, (j+1)*tile_w if j < n_tiles-1 else w
                    crop = img[y0:y1, x0:x1].copy()
                    tile_data.append((i, j, crop, tile_h, tile_w, crops_dir))

            with ProcessPoolExecutor(max_workers=min(multiprocessing.cpu_count(), len(tile_data))) as executor:
                list(executor.map(analyze_tile, tile_data))

            stitched = _stitch_image(n_tiles, h, w, tile_h, tile_w, crops_dir)
            os.makedirs(save_path, exist_ok=True)
            stitched_path = os.path.join(save_path, 'stitched_annotated.png')
            cv2.imwrite(stitched_path, stitched)

            self.status_var.set('Done!')
            self.show_image(stitched_path)
            messagebox.showinfo("Success", f"Processing completed.\n\nCrops saved in:\n{crops_dir}\nStitched image:\n{stitched_path}")
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def show_image(self, path):
        def _show():
            if not os.path.exists(path):
                return
            img = Image.open(path)
            w, h = self.img_canvas.winfo_width(), self.img_canvas.winfo_height()
            ratio = min(w / img.width, h / img.height, 1.0)
            img = img.resize((int(img.width * ratio), int(img.height * ratio)), Image.LANCZOS)
            self.tkimg = ImageTk.PhotoImage(img)
            self.img_canvas.delete("all")
            self.img_canvas.create_image(0, 0, anchor="nw", image=self.tkimg)
        self.root.after(100, _show)

    def open_report(self):
        base_save_path = self.save_path_entry.get()
        report = os.path.join(base_save_path, 'nasa_tiff_out', 'results.csv')
        if os.path.exists(report):
            os.system(f'open "{report}"' if sys.platform == 'darwin' else f'start {report}')
        else:
            messagebox.showwarning("Warning", "No report found.")


if __name__ == '__main__':
    multiprocessing.freeze_support()
    root = tk.Tk()
    root.geometry('900x700')
    app = AstroAnalyzerGUI(root)
    root.mainloop()
