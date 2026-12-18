#!/usr/bin/env python3
"""Render a GR II Positive desktop reference from a public GRKit effect export.

Use either a GRKit ``effects native`` export (``--effect-json``), or let the
public GRKit CLI read a locally supplied official firmware file (``--firmware``).
The firmware itself is never copied into this project.

Input PPM values are 8-bit display-encoded sRGB. They are converted to linear
sRGB primaries before entering the GRKit preview model. The model follows the
public GRKit v1.7.3 preview stages: target Standard matrix, base gamma, effect
matrix, native hue-sector stage, effect curve, and display chroma suppression.
The default base-gamma table is the published preview-test approximation
``(i / 255) ** 0.45 * 16000``; it is not a measurement of GR II or GR III.

Outputs are a modeled Standard baseline, Positive, Positive without the native
hue-sector stage, a row-major CSV, and a copy of the derived effect parameters.
This is a GRKit model, not a GR II camera rendering or an M9 color prediction.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any


UPSTREAM_VERSION = "GRKit v1.7.3"
UPSTREAM_SOURCE = "https://github.com/ahonn/GRKit/tree/v1.7.3"
MID_INDEX = 7.8
K = MID_INDEX / 0.18
Q13 = 8192.0
Q14 = 16384.0
Q10 = 1024.0
STANDARD_MATRICES = {
    "gr3": [8116, 743, -667, 15, 8598, -421, -244, 542, 7894],
    "gr4": [8736, 32, -576, 224, 8288, -320, -192, 448, 7936],
}
TARGET_FOR_EFFECT = {
    "gr2-positive-film": "gr3",
    "gr2-positive-film-gr4": "gr4",
}
BT601 = [77 / 256, 150 / 256, 29 / 256,
         -43 / 256, -85 / 256, 128 / 256,
         128 / 256, -107 / 256, -21 / 256]
CSY_OFFSET = [0.0, 512.0, 512.0, 432.0]
CSY_SLOPE = [73.0, 0.0, -7.0, -14.0]
CSY_BORDER = [0.0, 56.0, 768.0, 856.0]
QUADRANT_AT = [0, 3, 2, 1]

COLOR_PATCHES = [
    (255, 0, 0), (0, 255, 0), (0, 0, 255), (0, 255, 255),
    (255, 0, 255), (255, 255, 0), (255, 128, 0), (0, 128, 128),
    (128, 0, 128), (196, 132, 104), (82, 144, 58), (80, 148, 210),
    (190, 184, 174), (172, 184, 198), (96, 18, 12), (150, 198, 236),
]


def srgb_decode(value: float) -> float:
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def lookup(table: list[float], x: float) -> float:
    x = min(255.0, max(0.0, x))
    low = min(int(x), 254)
    fraction = x - low
    return table[low] * (1.0 - fraction) + table[low + 1] * fraction


def multiply(matrix: list[float], rgb: tuple[float, float, float]) -> tuple[float, float, float]:
    return tuple(sum(matrix[row * 3 + col] * rgb[col] for col in range(3)) for row in range(3))


def inverse3(matrix: list[float]) -> list[float]:
    a, b, c, d, e, f, g, h, i = matrix
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    if abs(det) < 1e-15:
        raise ValueError("singular display matrix")
    return [
        (e * i - f * h) / det, (c * h - b * i) / det, (b * f - c * e) / det,
        (f * g - d * i) / det, (a * i - c * g) / det, (c * d - a * f) / det,
        (d * h - e * g) / det, (b * g - a * h) / det, (a * e - b * d) / det,
    ]


RGB_FROM_BT601 = inverse3(BT601)


def display(codes: tuple[float, float, float]) -> tuple[float, float, float]:
    y, cb, cr = multiply(BT601, codes)
    y_code = min(1023.0, max(0.0, y * 1023.0))
    area = next((a for a in (3, 2, 1) if y_code >= CSY_BORDER[a]), 0)
    gain = min(1023.0, max(0.0, CSY_OFFSET[area] + CSY_SLOPE[area] * (y_code - CSY_BORDER[area]) / 8.0)) / 512.0
    out = codes if gain == 1.0 else multiply(RGB_FROM_BT601, (y, cb * gain, cr * gain))
    return tuple(min(1.0, max(0.0, value)) for value in out)


def hue_coordinate(rgb: tuple[float, float, float]) -> tuple[float, float] | None:
    cb = (-43 * rgb[0] - 85 * rgb[1] + 128 * rgb[2]) / 256.0
    cr = (128 * rgb[0] - 107 * rgb[1] - 21 * rgb[2]) / 256.0
    if cr >= 0.0:
        if cb >= 0.0:
            quadrant, a, b = 0, cr, cb
        else:
            quadrant, a, b = 3, -cb, cr
    elif cb >= 0.0:
        quadrant, a, b = 1, cb, -cr
    else:
        quadrant, a, b = 2, -cr, -cb
    if a + b <= 1e-12:
        return None
    local = 2048.0 * b / (a + b)
    return quadrant * 2048.0 + local, local


class NativeLook:
    """GRKit's public native-look preview stage, reconstructed from effect.json."""

    def __init__(self, value: dict[str, Any]):
        self.bounds = [int(v) for v in value["bounds"]]
        self.selectors = [int(v) for v in value["selectors"]]
        self.control = [int(v) for v in value["control"]]
        self.gains = [int(v) for v in value["gains"]]
        self.offsets = [[int(v) for v in row] for row in value["matrices"]]
        self.corrections = value["corrections"]
        if len(self.bounds) != 16 or len(self.selectors) != 20 or len(self.control) != 21:
            raise ValueError("native_look has an unexpected layout")
        if len(self.gains) != 5 or len(self.offsets) != 12 or len(self.corrections) != 4:
            raise ValueError("native_look has an unexpected bank or level count")
        if any(not 0 <= n < 12 for n in self.selectors):
            raise ValueError("native_look has a selector outside 0..11")
        self.matrices = [self._level_zero_matrix(bank) for bank in range(12)]
        self.slopes = [self._signed9(v) for v in self.control[14:18]]
        self.breaks = [0.0] + [float(v) for v in self.control[18:21]]

    @staticmethod
    def _signed9(value: int) -> int:
        return value - 0x200 if value & 0x100 else value

    def _level_zero_matrix(self, bank: int) -> list[float]:
        gain = self.gains[0]
        result = [0.0] * 9
        total = [0, 0, 0]
        for row in range(3):
            for j in range(2):
                # Match the signed integer rounding used by the GRKit native-look reader.
                value = (self.offsets[bank][row * 2 + j] * gain + 512) >> 10
                col = (row + 1 + j) % 3
                result[row * 3 + col] = value / Q10
                total[row] += value
        for row in range(3):
            result[row * 4] = (gain - total[row]) / Q10
        return result

    def apply(self, rgb: tuple[float, float, float]) -> tuple[float, float, float]:
        coordinate = hue_coordinate(rgb)
        if coordinate is None:
            return rgb
        joined, local = coordinate
        quarter = min(3, int(joined / 2048.0))
        q = QUADRANT_AT[quarter]
        segment = next((n for n, bound in enumerate(self.bounds[q * 4:q * 4 + 4]) if local >= bound), 4)
        bank = self.selectors[5 * q + segment]
        x = min(4095.0, max(0.0, 3000.0 * ((77 * rgb[0] + 150 * rgb[1] + 29 * rgb[2]) / 256.0)))
        k = next((i for i in (3, 2, 1, 0) if x >= self.breaks[i]), 0)
        weight = min(1.0, max(0.0, (self.control[10 + k] + self.slopes[k] * (x - self.breaks[k]) / 32.0) / 1024.0))
        moved = multiply(self.matrices[bank], rgb)
        return tuple(max(0.0, rgb[c] + weight * (moved[c] - rgb[c])) for c in range(3))


class Reference:
    def __init__(self, effect: dict[str, Any], target: str, gamma: list[float]):
        self.effect = effect
        self.target = target
        self.gamma = gamma
        self.base_matrix = [v / Q13 for v in STANDARD_MATRICES[target]]
        self.effect_matrix = [self._integer(v, "matrix") / Q13 for v in self._array(effect.get("matrix"), 9, "matrix")]
        raw_curves = effect.get("curves")
        if not isinstance(raw_curves, list) or len(raw_curves) != 3:
            raise ValueError("effect.json needs three curves")
        self.curves = []
        for curve in raw_curves:
            values = self._array(curve, 256, "curve")
            self.curves.append([self._integer(v, "curve value") for v in values])
        if any(not 0 <= v <= Q14 - 1 for curve in self.curves for v in curve):
            raise ValueError("curve value is outside Q14")
        post = effect.get("post_matrix")
        self.post = [v / Q13 for v in self._array(post, 9, "post_matrix")] if post is not None else [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0]
        native = effect.get("native_look")
        if not isinstance(native, dict):
            raise ValueError("effect.json has no native_look")
        self.native = NativeLook(native)

    @staticmethod
    def _array(value: Any, size: int, name: str) -> list[Any]:
        if not isinstance(value, list) or len(value) != size:
            raise ValueError(f"{name} must have {size} entries")
        return value

    @staticmethod
    def _integer(value: Any, name: str) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{name} entries must be integers")
        return value

    def _base_gamma(self, linear: float) -> float:
        return lookup(self.gamma, K * linear)

    def standard(self, linear: tuple[float, float, float]) -> tuple[float, float, float]:
        mixed = multiply(self.base_matrix, linear)
        codes = tuple(self._base_gamma(v) / Q14 for v in mixed)
        return display(codes)

    def positive(self, linear: tuple[float, float, float], with_hue: bool = True) -> tuple[float, float, float]:
        mixed = multiply(self.effect_matrix, linear)
        if with_hue:
            mixed = self.native.apply(mixed)
        codes = tuple(lookup(self.curves[c], self._base_gamma(mixed[c]) / 64.0) / Q14 for c in range(3))
        return display(multiply(self.post, codes))


def read_ppm(path: Path) -> tuple[int, int, bytes]:
    data = path.read_bytes()
    pos = 0

    def token() -> bytes:
        nonlocal pos
        while pos < len(data):
            if data[pos] in b" \t\r\n":
                pos += 1
            elif data[pos] == ord("#"):
                end = data.find(b"\n", pos)
                pos = len(data) if end < 0 else end + 1
            else:
                break
        start = pos
        while pos < len(data) and data[pos] not in b" \t\r\n#":
            pos += 1
        if start == pos:
            raise ValueError("incomplete PPM header")
        return data[start:pos]

    magic = token()
    if magic != b"P6":
        raise ValueError("input must be binary P6 PPM")
    width, height, maximum = (int(token()) for _ in range(3))
    if width < 1 or height < 1 or maximum != 255:
        raise ValueError("input PPM must have positive dimensions and maxval 255")
    if pos >= len(data) or data[pos] not in b" \t\r\n":
        raise ValueError("PPM maxval must be followed by whitespace")
    if data[pos:pos + 2] == b"\r\n":
        pos += 2
    else:
        pos += 1
    pixels = data[pos:]
    expected = width * height * 3
    if len(pixels) != expected:
        raise ValueError(f"PPM raster has {len(pixels)} bytes, expected {expected}")
    return width, height, pixels


def make_chart() -> tuple[int, int, bytes]:
    width, gray_rows, patch_height = 256, 16, 32
    pixels = bytearray()
    for _ in range(gray_rows):
        for x in range(width):
            pixels.extend((x, x, x))
    for row in range(4):
        for _ in range(patch_height):
            for x in range(width):
                pixels.extend(COLOR_PATCHES[row * 4 + x // 64])
    return width, gray_rows + 4 * patch_height, bytes(pixels)


def read_gamma(path: Path | None, model: str) -> list[float]:
    if path:
        value = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(value, dict):
            value = value.get("base_gamma")
        if not isinstance(value, list) or len(value) != 256:
            raise ValueError("base-gamma JSON must be a 256-value array or contain base_gamma")
        table = [float(v) for v in value]
    elif model == "preview-test":
        table = [(i / 255.0) ** 0.45 * 16000.0 for i in range(256)]
    else:
        # sRGB OETF sampled over the upstream model's linear-input index range.
        table = [((12.92 * (i / K)) if i / K <= 0.0031308 else 1.055 * (i / K) ** (1 / 2.4) - 0.055) * Q14 for i in range(256)]
    if any(not math.isfinite(v) for v in table) or any(table[i] > table[i + 1] for i in range(255)):
        raise ValueError("base-gamma table must be finite and monotone")
    return table


def run_native_cli(firmware: Path, cli: str) -> tuple[dict[str, Any], str]:
    executable = shutil.which(cli) or (cli if Path(cli).is_file() else None)
    if executable is None:
        raise ValueError(f"cannot find GRKit CLI: {cli}")
    with tempfile.TemporaryDirectory(prefix="gr2-positive-native-") as temp:
        output = Path(temp) / "native"
        command = [executable, "effects", "native", "--firmware", str(firmware), "--out", str(output)]
        result = subprocess.run(command, check=False, capture_output=True, text=True)
        if result.returncode:
            detail = result.stderr.strip() or result.stdout.strip()
            raise ValueError(f"GRKit native export failed ({result.returncode}): {detail}")
        effect_path = output / "gr2-positive-film" / "effect.json"
        if not effect_path.is_file():
            raise ValueError("GRKit native export did not write gr2-positive-film/effect.json")
        return json.loads(effect_path.read_text(encoding="utf-8")), f"{UPSTREAM_VERSION} CLI: effects native"


def resolve_source(args: argparse.Namespace) -> tuple[dict[str, Any], str]:
    if args.effect_json:
        return json.loads(args.effect_json.read_text(encoding="utf-8")), args.source_label or f"effect JSON: {args.effect_json.name}"
    return run_native_cli(args.firmware, args.grkit)


def quantize(rgb: tuple[float, float, float]) -> bytes:
    return bytes(min(255, max(0, int(math.floor(v * 255.0 + 0.5)))) for v in rgb)


def write_ppm(path: Path, width: int, height: int, pixels: bytes) -> None:
    path.write_bytes(f"P6\n{width} {height}\n255\n".encode("ascii") + pixels)


def verify_preview(reference: Reference, path: Path, size: int) -> dict[str, float | int]:
    expected = path.read_bytes()
    count = size ** 3 * 3
    if len(expected) != count:
        raise ValueError(f"preview LUT must be {count} bytes for a {size}^3 RGB table; got {len(expected)}")
    actual = bytearray()
    for b in range(size):
        for g in range(size):
            for r in range(size):
                srgb = (r / (size - 1), g / (size - 1), b / (size - 1))
                linear = tuple(srgb_decode(v) for v in srgb)
                actual.extend(quantize(reference.positive(linear)))
    errors = [abs(a - b) for a, b in zip(actual, expected)]
    return {
        "lut_size": size,
        "byte_count": count,
        "exact_channel_matches": sum(e == 0 for e in errors),
        "mean_absolute_error_codes": sum(errors) / len(errors),
        "max_absolute_error_codes": max(errors, default=0),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--effect-json", type=Path, help="GRKit v1.7.3 effects native JSON export")
    source.add_argument("--firmware", type=Path, help="local official GR II 3.00 ZIP/.frm; read by GRKit CLI")
    parser.add_argument("--grkit", default=os.environ.get("GRKIT_CLI", "grkit"), help="public GRKit CLI executable (default: grkit)")
    parser.add_argument("--source-label", help="human-readable label for a pre-exported effect JSON")
    parser.add_argument("--input", type=Path, help="8-bit sRGB P6 PPM; omitted uses an internal ramp and swatch chart")
    parser.add_argument("--out", type=Path, default=Path("/tmp/gr2-positive-reference"))
    parser.add_argument("--target", choices=("auto", "gr3", "gr4"), default="auto")
    parser.add_argument("--gamma-model", choices=("preview-test", "srgb"), default="preview-test")
    parser.add_argument("--base-gamma-json", type=Path, help="optional exact 256-value table (or object with base_gamma)")
    parser.add_argument("--preview-lut", type=Path, help="optional upstream 33^3 raw RGB preview LUT for a pointwise cross-check")
    parser.add_argument("--preview-size", type=int, default=33)
    args = parser.parse_args()
    try:
        effect, source_label = resolve_source(args)
        effect_id = effect.get("effect_id")
        target = args.target if args.target != "auto" else TARGET_FOR_EFFECT.get(effect_id)
        if target not in STANDARD_MATRICES:
            raise ValueError("--target is required unless effect_id is a known GR II Positive export")
        expected_id = "gr2-positive-film" if target == "gr3" else "gr2-positive-film-gr4"
        if effect_id != expected_id:
            raise ValueError(f"effect_id {effect_id!r} does not match target {target!r} ({expected_id})")
        gamma = read_gamma(args.base_gamma_json, args.gamma_model)
        reference = Reference(effect, target, gamma)
        if args.input:
            width, height, source_pixels = read_ppm(args.input)
            input_label = args.input.name
        else:
            width, height, source_pixels = make_chart()
            input_label = "built-in gray ramp and 4x4 RGB swatch chart"

        std = bytearray()
        pos = bytearray()
        ablated = bytearray()
        csv_path = args.out / "samples.csv"
        args.out.mkdir(parents=True, exist_ok=True)
        with csv_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow([
                "x", "y", "input_srgb_r", "input_srgb_g", "input_srgb_b",
                "linear_r", "linear_g", "linear_b",
                "standard_r", "standard_g", "standard_b",
                "positive_r", "positive_g", "positive_b",
                "positive_no_hue_r", "positive_no_hue_g", "positive_no_hue_b",
            ])
            for pixel_index in range(width * height):
                encoded = tuple(source_pixels[pixel_index * 3 + c] / 255.0 for c in range(3))
                linear = tuple(srgb_decode(v) for v in encoded)
                s = quantize(reference.standard(linear))
                p = quantize(reference.positive(linear))
                a = quantize(reference.positive(linear, with_hue=False))
                std.extend(s)
                pos.extend(p)
                ablated.extend(a)
                x, y = pixel_index % width, pixel_index // width
                writer.writerow([x, y, *source_pixels[pixel_index * 3:pixel_index * 3 + 3], *linear, *s, *p, *a])

        write_ppm(args.out / "standard.ppm", width, height, bytes(std))
        write_ppm(args.out / "positive.ppm", width, height, bytes(pos))
        write_ppm(args.out / "positive_no_hue.ppm", width, height, bytes(ablated))
        (args.out / "effect.json").write_text(json.dumps(effect, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        preview_result = verify_preview(reference, args.preview_lut, args.preview_size) if args.preview_lut else None
        metadata = {
            "model": "GRKit native Positive Film relative effect, desktop approximation",
            "source": source_label,
            "upstream": UPSTREAM_VERSION,
            "upstream_source": UPSTREAM_SOURCE,
            "effect_id": effect_id,
            "target": target,
            "input": {"name": input_label, "format": "P6 PPM, RGB8", "encoding": "sRGB display encoded", "matrix_input": "linear sRGB after inverse transfer"},
            "base_gamma": {"model": args.gamma_model if not args.base_gamma_json else "user supplied 256-value table", "table": args.base_gamma_json.name if args.base_gamma_json else None, "assumption": "preview-test table (i/255)^0.45*16000; not a camera measurement" if not args.base_gamma_json and args.gamma_model == "preview-test" else None},
            "target_standard_matrix_q13": STANDARD_MATRICES[target],
            "effect_interpretation": "GRKit export contains Positive relative to GR II Standard, composed onto the selected GR III/GR IV Standard matrix; the native_look is a relative hue-sector correction and curves are Positive after inverse Standard.",
            "outputs": ["standard.ppm", "positive.ppm", "positive_no_hue.ppm", "samples.csv", "effect.json"],
            "upstream_preview_check": preview_result,
            "evidence_boundary": "Desktop model of GRKit's public preview algorithm. No GR II camera output or Leica M9 behavior is established.",
        }
        (args.out / "metadata.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if preview_result:
            print(f"upstream preview check: MAE={preview_result['mean_absolute_error_codes']:.6f} code, max={preview_result['max_absolute_error_codes']}, exact={preview_result['exact_channel_matches']}/{preview_result['byte_count']}")
        print(f"source: {source_label}; target: {target}; input: {input_label} ({width}x{height})")
        for name in ("standard.ppm", "positive.ppm", "positive_no_hue.ppm", "samples.csv", "effect.json", "metadata.json"):
            print(f"wrote: {args.out / name}")
        print("evidence boundary: modeled GRKit preview only; not a GR II camera render")
        return 0
    except (OSError, ValueError, json.JSONDecodeError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
