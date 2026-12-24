#!/usr/bin/env python3
"""Render deterministic, RGBA4444-quantized previews of the ModsUI deck.

The top-level module names are taken from pack/components. Enabled/error states
and the folder/submenu examples are preview states, not runtime observations.
"""
from __future__ import annotations

import re
import struct
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
FONT = HERE / "modsui_font.h"
LAYOUT = HERE / "mods_ui_layout.h"
OUT = HERE / "build/previews"


def constants() -> dict[str, int]:
    text = LAYOUT.read_text(encoding="utf-8")
    return {name: int(value) for name, value in re.findall(r"^#define\s+(MUI_[A-Z0-9_]+)\s+(\d+)\s*$", text, re.M)}


def parse_font(text: str, name: str) -> tuple[list[tuple[int, ...]], bytes]:
    meta_match = re.search(rf"{name}_meta\[96\]\s*=\s*\{{(.*?)\}};", text, re.S)
    data_match = re.search(rf"{name}_data\[\d+\]\s*=\s*\{{(.*?)\}};", text, re.S)
    if not meta_match or not data_match:
        raise ValueError(f"Could not parse {name} font from {FONT}")
    metadata = [tuple(int(n) for n in row) for row in re.findall(r"\{([^{}]+)\}", meta_match.group(1))
                for row in [re.findall(r"\d+", row)]]
    data = bytes(int(n) for n in re.findall(r"\d+", data_match.group(1)))
    if len(metadata) != 96 or any(len(row) != 7 for row in metadata):
        raise ValueError(f"Unexpected {name} glyph metadata shape")
    return metadata, data


class Canvas:
    def __init__(self, width: int, height: int, fonts: dict[str, tuple[list[tuple[int, ...]], bytes]]):
        self.w, self.h, self.fonts = width, height, fonts
        self.pixels = bytearray(width * height * 4)
        self.text_boxes: list[tuple[int, int, int, int, str]] = []
        self.clip = (0, 66, width, height)
        self.fill((0, 0, width, height), (0x00, 0x00, 0x00, 0xff))

    def blend_pixel(self, x: int, y: int, color: tuple[int, int, int, int], coverage: int) -> bool:
        cx0, cy0, cx1, cy1 = self.clip
        if not (cx0 <= x < cx1 and cy0 <= y < cy1) or coverage <= 0:
            return False
        idx = (y * self.w + x) * 4
        dst = self.pixels[idx:idx + 4]
        alpha = (color[3] * coverage + 127) // 255
        inv = 255 - alpha
        for ch in range(3):
            self.pixels[idx + ch] = (color[ch] * alpha + dst[ch] * inv + 127) // 255
        self.pixels[idx + 3] = 255
        return True

    def fill(self, rect: tuple[int, int, int, int], color: tuple[int, int, int, int]) -> None:
        x, y, w, h = rect
        cx0, cy0, cx1, cy1 = self.clip
        x0, y0, x1, y1 = max(cx0, x), max(cy0, y), min(cx1, x + w), min(cy1, y + h)
        if x1 <= x0 or y1 <= y0:
            return
        if color[3] == 255:
            px = bytes(color)
            for py in range(y0, y1):
                start = (py * self.w + x0) * 4
                self.pixels[start:start + (x1 - x0) * 4] = px * (x1 - x0)
        else:
            for py in range(y0, y1):
                for px in range(x0, x1):
                    self.blend_pixel(px, py, color, 255)

    @staticmethod
    def _inside_round(px: int, py: int, x: int, y: int, w: int, h: int, radius: int) -> bool:
        if px < x or px >= x + w or py < y or py >= y + h:
            return False
        radius = min(radius, w // 2, h // 2)
        if radius <= 0:
            return True
        cx = x + radius if px < x + radius else (x + w - radius - 1 if px >= x + w - radius else px)
        cy = y + radius if py < y + radius else (y + h - radius - 1 if py >= y + h - radius else py)
        if cx == px or cy == py:
            return True
        dx, dy = px - cx, py - cy
        return dx * dx + dy * dy <= radius * radius

    def round_rect(self, x: int, y: int, w: int, h: int, radius: int,
                   color: tuple[int, int, int, int]) -> None:
        cx0, cy0, cx1, cy1 = self.clip
        for py in range(max(cy0, y), min(cy1, y + h)):
            for px in range(max(cx0, x), min(cx1, x + w)):
                if self._inside_round(px, py, x, y, w, h, radius):
                    self.blend_pixel(px, py, color, 255)

    def outline(self, x: int, y: int, w: int, h: int, radius: int, thickness: int,
                color: tuple[int, int, int, int]) -> None:
        cx0, cy0, cx1, cy1 = self.clip
        for py in range(max(cy0, y), min(cy1, y + h)):
            for px in range(max(cx0, x), min(cx1, x + w)):
                outer = self._inside_round(px, py, x, y, w, h, radius)
                inner = self._inside_round(px, py, x + thickness, y + thickness,
                                           w - thickness * 2, h - thickness * 2,
                                           max(0, radius - thickness))
                if outer and not inner:
                    self.blend_pixel(px, py, color, 255)

    def width(self, s: str, size: str = "mf19") -> int:
        meta, _ = self.fonts[size]
        pen, right = 0, 0
        for ch in s:
            glyph = meta[(ord(ch) if 32 <= ord(ch) <= 127 else 32) - 32]
            right = max(right, pen + glyph[1] + glyph[3])
            pen += glyph[0]
        return max(pen, right)

    def fitted(self, s: str, max_width: int, size: str) -> str:
        if self.width(s, size) <= max_width:
            return s
        result = ""
        for ch in s:
            if self.width(result + ch + "...", size) > max_width:
                break
            result += ch
        return result + "..." if max_width >= self.width("...", size) else ""

    def text(self, s: str, x: int, y: int, max_width: int,
             color: tuple[int, int, int, int], size: str = "mf19") -> None:
        s = self.fitted(s, max_width, size)
        meta, data = self.fonts[size]
        start_x = x
        min_x, min_y, max_x, max_y = self.w, self.h, -1, -1
        for ch in s:
            code = ord(ch) if 32 <= ord(ch) <= 127 else 32
            adv, x0, y0, gw, gh, _pad, off = meta[code - 32]
            stride = (gw + 1) // 2
            for gy in range(gh):
                for gx in range(gw):
                    packed = data[off + gy * stride + gx // 2]
                    alpha4 = packed >> 4 if gx & 1 else packed & 0xF
                    if alpha4:
                        px, py = x + x0 + gx, y + y0 + gy
                        if self.blend_pixel(px, py, color, alpha4 * 17):
                            min_x, min_y = min(min_x, px), min(min_y, py)
                            max_x, max_y = max(max_x, px), max(max_y, py)
            x += adv
        if max_x >= min_x:
            self.text_boxes.append((min_x, min_y, max_x + 1, max_y + 1, s))
        if x - start_x > max_width or max_x >= start_x + max_width:
            raise AssertionError(f"text width exceeded its clip: {s!r}")

    def png(self, path: Path) -> None:
        # Match the OSD's 4-bit quantization exactly: every channel is nibble*0x11.
        quantized = bytearray(len(self.pixels))
        for i, value in enumerate(self.pixels):
            quantized[i] = (value // 17) * 17
        if any(v % 17 for v in quantized):
            raise AssertionError("non-RGBA4444 pixel channel in preview")
        scanlines = bytearray()
        stride = self.w * 4
        for y in range(self.h):
            scanlines.append(0)
            scanlines.extend(quantized[y * stride:(y + 1) * stride])

        def chunk(tag: bytes, body: bytes) -> bytes:
            return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)

        png = (b"\x89PNG\r\n\x1a\n" +
               chunk(b"IHDR", struct.pack(">IIBBBBB", self.w, self.h, 8, 6, 0, 0, 0)) +
               chunk(b"IDAT", zlib.compress(bytes(scanlines), 9)) + chunk(b"IEND", b""))
        path.write_bytes(png)
        for x0, y0, x1, y1, label in self.text_boxes:
            if x0 < 0 or x1 > self.w or y0 < 66 or y1 > self.h:
                raise AssertionError(f"text outside owned area: {label!r} {(x0, y0, x1, y1)}")
        for i, a in enumerate(self.text_boxes):
            for b in self.text_boxes[i + 1:]:
                if max(a[0], b[0]) < min(a[2], b[2]) and max(a[1], b[1]) < min(a[3], b[3]):
                    raise AssertionError(f"text overlap: {a[4]!r} / {b[4]!r}")


def palette(theme: str) -> dict[str, tuple[int, int, int, int]]:
    themes = {
        "amber": ((0xff, 0xaa, 0x00, 0xff), (0x33, 0x22, 0x00, 0xff)),
        "red": ((0xee, 0x22, 0x22, 0xff), (0x33, 0x11, 0x11, 0xff)),
        "cyan": ((0x00, 0xdd, 0xff, 0xff), (0x00, 0x22, 0x33, 0xff)),
    }
    accent, dim = themes[theme]
    return {"bg": (0x00, 0x00, 0x00, 0xff), "card": (0x11, 0x11, 0x11, 0xff),
            "hi": (0x22, 0x22, 0x22, 0xff), "line": (0x33, 0x33, 0x33, 0xff),
            "line_hi": (0x55, 0x55, 0x55, 0xff), "text": (0xee, 0xee, 0xee, 0xff),
            "sub": (0x99, 0x99, 0x99, 0xff), "faint": (0x66, 0x66, 0x66, 0xff),
            "err": (0xee, 0x33, 0x33, 0xff), "toast": (0x11, 0x11, 0x11, 0xee),
            "accent": accent, "accent_dim": dim}


def rounded(c: Canvas, x: int, y: int, w: int, h: int, radius: int,
            fill: tuple[int, int, int, int], border: tuple[int, int, int, int] | None = None,
            thickness: int = 1) -> None:
    c.round_rect(x, y, w, h, radius, fill)
    if border:
        # Draw a ring by painting the outer shape then restoring its inner fill.
        c.round_rect(x, y, w, h, radius, border)
        c.round_rect(x + thickness, y + thickness, w - thickness * 2, h - thickness * 2,
                     max(0, radius - thickness), fill)


def draw_chevron(c: Canvas, cx: int, cy: int, size: int, col: tuple[int, int, int, int],
                 right: bool = True) -> None:
    for i in range(size + 1):
        x = cx - size // 2 + i if right else cx + size // 2 - i
        dy = size - i
        c.fill((x, cy - dy - 1, 2, 3), col)
        c.fill((x, cy + dy - 1, 2, 3), col)


def draw_toggle(c: Canvas, x: int, y: int, on: bool, p: dict[str, tuple[int, int, int, int]]) -> None:
    rounded(c, x, y, 32, 16, 8, p["accent"] if on else p["accent_dim"], p["accent"] if on else p["line_hi"])
    c.round_rect(x + (18 if on else 2), y + 2, 12, 12, 6, p["text"])


def draw_preview(name: str, width: int, height: int, fonts: dict[str, tuple[list[tuple[int, ...]], bytes]]) -> Canvas:
    if name == "grid_red_submenu":
        theme, layout, view, selected, title = "red", 0, "submenu", 2, "SMNU sample"
        rows = [
            {"title": "Mod Status", "sub": "Enabled", "control": "toggle", "on": True},
            {"title": "SMNU Item 0", "value": "Option 0", "control": "item"},
            {"title": "SMNU Item 1", "value": "Option 1", "control": "item"},
            {"title": "SMNU Item 2", "value": "Option 0", "control": "item"},
        ]
    elif name == "list_cyan":
        theme, layout, view, selected, title = "cyan", 1, "top", 3, "MODS"
        rows = [
            {"title": "Mods UI", "sub": "Enabled", "control": "toggle", "on": True},
            {"title": "QuickMenu", "sub": "Enabled", "control": "toggle", "on": True},
            {"title": "FilmSims3D", "sub": "Disabled", "control": "toggle", "on": False},
            {"title": "ArriCurves", "sub": "Action", "control": "arrow"},
            {"title": "Pro422Bitrate", "sub": "Action", "control": "arrow"},
            {"title": "RecipeLab", "sub": "Disabled", "control": "toggle", "on": False},
            {"title": "MenuTouchFull", "sub": "Enabled", "control": "toggle", "on": True},
            {"title": "VcdPatch2304", "sub": "Disabled", "control": "toggle", "on": False},
            {"title": "RouteFYuvProbe", "sub": "ERR", "control": "error"},
            {"title": "Appearance", "sub": "List / Ice Cyan", "control": "arrow"},
        ]
    elif name == "grid_appearance":
        theme, layout, view, selected, title = "amber", 0, "appearance", 0, "Appearance"
        rows = [
            {"title": "Layout", "value": "Grid", "control": "value"},
            {"title": "Theme", "value": "Amber", "control": "value"},
        ]
    else:
        theme, layout, view, selected, title = "amber", 0, "top", 2, "MODS"
        rows = [
            {"title": "Mods UI", "sub": "Enabled", "control": "toggle", "on": True},
            {"title": "QuickMenu", "sub": "Enabled", "control": "toggle", "on": True},
            {"title": "FilmSims3D", "sub": "Disabled", "control": "toggle", "on": False},
            {"title": "ArriCurves", "sub": "Action", "control": "arrow"},
            {"title": "Pro422Bitrate", "sub": "Disabled", "control": "toggle", "on": False},
            {"title": "Diagnostics", "sub": "WallB1ErrTrace", "control": "arrow", "folder": True},
            {"title": "RouteFYuvProbe", "sub": "ERR", "control": "error"},
            {"title": "VcdPatch2304", "sub": "Disabled", "control": "toggle", "on": False},
            {"title": "RecipeLab", "sub": "Disabled", "control": "toggle", "on": False},
            {"title": "MenuTouchFull", "sub": "Enabled", "control": "toggle", "on": True},
            {"title": "Appearance", "sub": "Grid / Amber", "control": "arrow"},
        ]

    p = palette(theme)
    c = Canvas(width, height, fonts)
    c.fill((0, 0, width, height), p["bg"])
    c.fill((0, 66, width, 1), p["line"])
    c.fill((18, 66, 44, 2), p["accent"])
    if view == "top":
        c.text("MODS", 18, 67, 255, p["text"], "mf24")
        c.round_rect(382, 80, 7, 7, 3, p["accent"])
        c.text("3 ACTIVE  4/12", 399, 75, 135, p["accent"])
        rounded(c, 548, 73, 74, 28, 8, p["card"], p["line"])
        c.text("STYLE", 555, 78, 60, p["accent"])
    else:
        draw_chevron(c, 30, 87, 8, p["text"], right=False)
        c.text(title, 56, 67, 270, p["text"], "mf24")
        c.text(f"{selected + 1} / {len(rows)}", 530, 76, 82, p["sub"])
    c.fill((0, 105, width, 1), p["line"])

    grid_x, grid_y, grid_w, grid_h, grid_xstep, grid_step = 18, 114, 296, 72, 308, 80
    list_x, list_y, list_w, list_h, list_step = 18, 114, 604, 46, 50
    c.clip = (0, 114, width, 438)
    if layout == 0:
        total_rows = (len(rows) + 1) // 2
        max_scroll = max(0, total_rows * grid_step - (438 - 114))
        scroll = 0
        for i, row in enumerate(rows):
            x = grid_x + (i & 1) * grid_xstep
            y = grid_y + (i // 2) * grid_step - scroll
            if y + grid_h < 114 or y + grid_h > 438:
                continue
            is_sel = i == selected
            bg = p["hi"] if is_sel else p["card"]
            rounded(c, x, y, grid_w, grid_h, 8, bg, p["line"])
            if row.get("on") or row.get("folder"):
                c.round_rect(x + 1, y + 10, 3, grid_h - 20, 1, p["accent"])
            if row.get("folder"):
                draw_chevron(c, x + grid_w - 20, y + grid_h // 2, 6, p["sub"])
                right = x + grid_w - 42
            elif row["control"] in ("toggle", "arrow"):
                right = x + grid_w - (48 if row["control"] == "toggle" else 42)
                if row["control"] == "toggle":
                    draw_toggle(c, x + grid_w - 44, y + 28, bool(row.get("on")), p)
                else:
                    draw_chevron(c, x + grid_w - 20, y + grid_h // 2, 6, p["sub"])
            elif row["control"] == "error":
                right = x + grid_w - 12
            elif row["control"] == "value":
                value = row.get("value", "")
                value_w = c.width(value)
                c.text(value, x + grid_w - 16 - value_w, y + 41, 106,
                       p["accent"] if is_sel else p["sub"])
                right = x + 106
            else:
                right = x + grid_w - 12
            c.text(row["title"], x + 14, y + 3, max(1, right - (x + 18)), p["text"], "mf24")
            if row["control"] == "item":
                c.text(row.get("value", ""), x + 14, y + 39, grid_w - 28, p["accent"] if is_sel else p["sub"])
            elif row["control"] != "value":
                c.text(row.get("sub", ""), x + 14, y + 39, grid_w - 28,
                       p["err"] if row["control"] == "error" else p["sub"])
            if is_sel:
                c.outline(x, y, grid_w, grid_h, 8, 2, p["accent"])
        if max_scroll:
            vis_h = 324
            total_h = total_rows * grid_step
            bar_h = max(32, vis_h * vis_h // total_h)
            c.round_rect(width - 8, grid_y, 3, bar_h, 1, p["accent"])
    else:
        total_h = len(rows) * list_step
        max_scroll = max(0, total_h - (list_y + 324 - list_y))
        scroll = 0
        for i, row in enumerate(rows):
            x, y = list_x, list_y + i * list_step - scroll
            if y + list_h < 114 or y + list_h > 438:
                continue
            is_sel = i == selected
            rounded(c, x, y, list_w, list_h, 6, p["hi"] if is_sel else p["card"], p["line"])
            if row.get("on"):
                c.round_rect(x + 1, y + 9, 3, list_h - 18, 1, p["accent"])
            control = row["control"]
            if control == "toggle":
                title_right = x + list_w - 48
                draw_toggle(c, x + list_w - 44, y + 15, bool(row.get("on")), p)
            elif control in ("arrow", "error"):
                title_right = x + list_w - 170
                if control == "arrow":
                    c.text(row.get("sub", ""), x + list_w - 158, y + 12, 104, p["sub"])
                    draw_chevron(c, x + list_w - 20, y + list_h // 2, 6, p["sub"])
                else:
                    c.text("ERR", x + list_w - 58, y + 12, 48, p["err"])
            else:
                value = row.get("value", "")
                value_w = c.width(value)
                c.text(value, x + list_w - 16 - value_w, y + 12, 164,
                       p["accent"] if is_sel else p["sub"])
                title_right = x + list_w - 190
            c.text(row["title"], x + 14, y + 12, title_right - (x + 20), p["text"])
            if is_sel:
                c.outline(x, y, list_w, list_h, 6, 2, p["accent"])
        if max_scroll:
            c.round_rect(width - 8, list_y, 3, 34, 1, p["accent"])

    c.clip = (0, 66, width, height)
    c.fill((0, 446, width, 1), p["line"])
    hint = ("OK / Tap: Toggle   Wheel: Move   L/R: Tabs   MENU: Exit" if view == "top" else
            "OK / Right: Change   Wheel: Move   Left: Back" if view == "appearance" else
            "OK / Tap: Toggle   Wheel: Move   Left: Back   MENU: Exit")
    hint_w = c.width(hint)
    c.text(hint, (width - hint_w) // 2, 450, width - 24, p["faint"])
    return c


def main() -> None:
    dims = constants()
    if dims.get("MUI_W") != 640 or dims.get("MUI_H") != 480:
        raise SystemExit("preview geometry does not match the shared C header")
    font_text = FONT.read_text(encoding="utf-8")
    fonts = {name: parse_font(font_text, name) for name in ("mf19", "mf24")}
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("grid_amber", "grid_red_submenu", "list_cyan", "grid_appearance"):
        canvas = draw_preview(name, dims["MUI_W"], dims["MUI_H"], fonts)
        path = OUT / f"{name}.png"
        canvas.png(path)
        print(f"{path}: {dims['MUI_W']}x{dims['MUI_H']} RGBA4444-quantized")


if __name__ == "__main__":
    main()
