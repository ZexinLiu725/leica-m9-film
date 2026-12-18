#!/usr/bin/env python3
"""Generate and JPEG-check a tiny offline M9 tone-curve switch prototype.

The curve format and lookup rule follow the MIT-licensed desktop reference
`jacobjuul/leica-m9-firmware` at commit 5e41cc5 (`m9core::pipeline::develop`):
2048 entries, 8-bit output, index = trunc(x * 2047), one curve shared by RGB.
This isolates that last stage with a synthetic RGB chart, identity matrix, and
unity gains. It does not model the full camera pipeline.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path


CURVE_LEN = 2048
CURVE_OFF = 0x0CF8
CURVE_COUNT = 20
WIDTH = 256
GRAY_HEIGHT = 16
COLOR_PATCHES = [
    ("red", (255, 0, 0)), ("green", (0, 255, 0)), ("blue", (0, 0, 255)),
    ("cyan", (0, 255, 255)), ("magenta", (255, 0, 255)), ("yellow", (255, 255, 0)),
    ("orange", (255, 128, 0)), ("teal", (0, 128, 128)), ("purple", (128, 0, 128)),
    ("skin-like", (196, 132, 104)), ("leaf-like", (82, 144, 58)),
    ("sky-like", (80, 148, 210)), ("warm gray", (190, 184, 174)),
    ("cool gray", (172, 184, 198)), ("dark red", (96, 18, 12)),
    ("light blue", (150, 198, 236)),
]
DEFAULT_OUT = Path("/tmp/m9-curve-switch-demo")


def read_base_curve(args: argparse.Namespace) -> tuple[bytes | None, str]:
    if args.curve:
        curve = args.curve.read_bytes()
        label = args.baseline_label or f"provided curve {args.curve.name}"
    elif args.luts:
        if args.curve_index is None:
            raise ValueError("--luts requires --curve-index; no factory mapping is assumed")
        if not 0 <= args.curve_index < CURVE_COUNT:
            raise ValueError(f"--curve-index must be 0..{CURVE_COUNT - 1}")
        data = args.luts.read_bytes()
        start = CURVE_OFF + args.curve_index * CURVE_LEN
        curve = data[start : start + CURVE_LEN]
        label = args.baseline_label or f"provided LUTS curve index {args.curve_index}"
    else:
        if args.curve_index is not None:
            raise ValueError("--curve-index is only used with --luts")
        return None, "direct pass-through (no M9 curve loaded)"

    if len(curve) != CURVE_LEN:
        raise ValueError(f"base curve must be exactly {CURVE_LEN} bytes; got {len(curve)}")
    if any(curve[i] < curve[i - 1] for i in range(1, CURVE_LEN)):
        raise ValueError("base curve must be monotone non-decreasing")
    return curve, label


def raised_curve(base: bytes, fraction: float) -> bytes:
    """Lift the middle of the base curve while preserving both endpoints."""
    low, high = base[0], base[-1]
    if high <= low:
        raise ValueError("base curve has no output range to lift")
    out = bytearray(CURVE_LEN)
    for i, value in enumerate(base):
        bump = round(fraction * 4 * (value - low) * (high - value) / (high - low))
        out[i] = min(high, value + bump)
    return bytes(out)


def apply_curve(rgb: bytes, curve: bytes | None) -> bytes:
    if curve is None:
        return rgb
    last = CURVE_LEN - 1
    out = bytearray(len(rgb))
    for i, value in enumerate(rgb):
        # input value / 255 is normalized x in the upstream RGB pipeline
        out[i] = curve[int((value / 255.0) * last)]
    return bytes(out)


def make_chart() -> bytes:
    """One 256-step gray ramp over a 4x4 grid of digital RGB swatches."""
    color_height = 32
    height = GRAY_HEIGHT + 4 * color_height
    pixels = bytearray()
    for _y in range(GRAY_HEIGHT):
        for x in range(WIDTH):
            pixels.extend((x, x, x))
    for row in range(4):
        for _y in range(color_height):
            for x in range(WIDTH):
                col = x // 64
                pixels.extend(COLOR_PATCHES[row * 4 + col][1])
    return f"P6\n{WIDTH} {height}\n255\n".encode("ascii") + bytes(pixels)


def read_ppm(data: bytes) -> tuple[int, int, bytes]:
    """Read the P6 PPM output returned by ImageMagick."""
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
        return data[start:pos]

    magic, w, h, maximum = token(), int(token()), int(token()), int(token())
    if magic != b"P6" or maximum != 255 or pos >= len(data):
        raise ValueError("ImageMagick returned an unsupported PPM")
    if data[pos : pos + 2] == b"\r\n":
        pos += 2
    else:
        pos += 1
    pixels = data[pos:]
    if len(pixels) != w * h * 3:
        raise ValueError(f"decoded PPM pixel length mismatch: {len(pixels)} != {w * h * 3}")
    return w, h, pixels


def magick_command() -> list[str]:
    if path := shutil.which("magick"):
        return [path]
    if path := shutil.which("convert"):
        return [path]
    raise RuntimeError("ImageMagick is required for JPEG encode/decode (magick or convert not found)")


def encode_jpeg(command: list[str], ppm: bytes, path: Path, quality: int) -> None:
    subprocess.run(
        command + ["ppm:-", "-sampling-factor", "4:4:4", "-quality", str(quality), str(path)],
        input=ppm, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )


def decode_jpeg(command: list[str], path: Path) -> tuple[int, int, bytes]:
    result = subprocess.run(
        command + [str(path), "-depth", "8", "ppm:-"],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    return read_ppm(result.stdout)


def gray_at(pixels: bytes, width: int, value: int) -> tuple[int, int, int]:
    offset = ((GRAY_HEIGHT // 2) * width + value) * 3
    return tuple(pixels[offset : offset + 3])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("compare", "direct", "raised"), default="compare")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--curve", type=Path, help="optional 2048-byte base curve")
    parser.add_argument("--luts", type=Path, help="optional extracted LUTS.bin")
    parser.add_argument("--curve-index", type=int, help="required with --luts; mapping must be verified by caller")
    parser.add_argument("--baseline-label", help="label for a supplied curve")
    parser.add_argument("--lift", type=float, default=0.12, help="midtone lift fraction (default: 0.12)")
    parser.add_argument("--quality", type=int, default=95)
    args = parser.parse_args()
    if args.curve and args.luts:
        parser.error("choose --curve or --luts, not both")
    if args.curve_index is not None and not args.luts:
        parser.error("--curve-index requires --luts")
    if not 0 <= args.lift <= 0.30 or not 1 <= args.quality <= 100:
        parser.error("--lift must be 0..0.30 and --quality 1..100")
    try:
        base_curve, baseline_label = read_base_curve(args)
        raise_base = base_curve if base_curve is not None else bytes(
            round(i * 255 / (CURVE_LEN - 1)) for i in range(CURVE_LEN)
        )
        raised = raised_curve(raise_base, args.lift)
        command = magick_command()
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))

    args.out.mkdir(parents=True, exist_ok=True)
    source = make_chart()
    source_path = args.out / "input.ppm"
    source_path.write_bytes(source)
    baseline_ppm = f"P6\n{WIDTH} {GRAY_HEIGHT + 128}\n255\n".encode("ascii") + apply_curve(source.split(b"\n", 3)[-1], base_curve)
    raised_ppm = f"P6\n{WIDTH} {GRAY_HEIGHT + 128}\n255\n".encode("ascii") + apply_curve(source.split(b"\n", 3)[-1], raised)

    if args.mode == "compare":
        outputs = [("baseline-a.jpg", baseline_ppm), ("raised.jpg", raised_ppm), ("baseline-b.jpg", baseline_ppm)]
    elif args.mode == "direct":
        outputs = [("direct.jpg", baseline_ppm)]
    else:
        outputs = [("raised.jpg", raised_ppm)]
    decoded = {}
    for name, ppm in outputs:
        path = args.out / name
        encode_jpeg(command, ppm, path, args.quality)
        decoded[name] = decode_jpeg(command, path)

    check_results = {}
    if args.mode == "compare":
        _, _, a = decoded["baseline-a.jpg"]
        _, _, b = decoded["baseline-b.jpg"]
        _, _, lifted = decoded["raised.jpg"]
        baseline_mid = gray_at(a, WIDTH, 128)
        restored_mid = gray_at(b, WIDTH, 128)
        raised_mid = gray_at(lifted, WIDTH, 128)
        check_results["baseline_A_equals_B_after_JPEG_readback"] = a == b
        if args.lift == 0:
            mid_matches_request = raised_mid == baseline_mid
        elif base_curve is None:
            mid_matches_request = sum(raised_mid) > sum(baseline_mid)
        else:
            mid_matches_request = sum(raised_mid) >= sum(baseline_mid)
        check_results["raised_gray128_matches_requested_lift_after_JPEG_readback"] = mid_matches_request
        check_results["input_chart_gray128_is_128"] = gray_at(source.split(b"\n", 3)[-1], WIDTH, 128) == (128, 128, 128)
        if not all(check_results.values()):
            raise SystemExit(f"JPEG readback validation failed: {check_results}")
        print(f"baseline A/B decoded gray128: {baseline_mid} / {restored_mid}")
        print(f"raised decoded gray128: {raised_mid}; delta per channel {tuple(raised_mid[i] - baseline_mid[i] for i in range(3))}")
        print(f"readback checks: {check_results}")
    else:
        name = outputs[0][0]
        _, _, pixels = decoded[name]
        print(f"{name} decoded gray128: {gray_at(pixels, WIDTH, 128)}")

    print(f"baseline: {baseline_label}")
    print(f"raised curve: +{args.lift:.0%} smooth parabola in the output range; 2048-entry shared RGB LUT")
    print(f"ImageMagick: {' '.join(command)}")
    for name, _ in outputs:
        print(f"wrote: {args.out / name}")
    print(f"wrote: {source_path}")
    print("evidence boundary: synthetic RGB and desktop JPEG encode/decode only; no M9 firmware mapping or camera output is established")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
