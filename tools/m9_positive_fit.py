#!/usr/bin/env python3
"""Test the M9 matrix/shared-curve shape against a desktop RGB reference.

This is a capacity test in a common synthetic RGB domain, without measured
camera-space calibration. It never writes parameters or firmware to a camera.
"""

from __future__ import annotations

import argparse
import itertools
import json
from pathlib import Path

import numpy as np

from m9_curve_switch import COLOR_PATCHES, CURVE_LEN, read_ppm


MATRIX_SCALE = 8192
TRAIN_LEVELS = (12, 36, 64, 93, 122, 152, 181, 208, 232, 248)
HOLDOUT_LEVELS = (23, 49, 78, 107, 137, 167, 195, 220, 241)


def chart_samples():
    gray = np.repeat(np.arange(256, dtype=np.uint8)[:, None], 3, axis=1)
    train = np.array(list(itertools.product(TRAIN_LEVELS, repeat=3)), dtype=np.uint8)
    holdout = np.array(list(itertools.product(HOLDOUT_LEVELS, repeat=3)), dtype=np.uint8)
    named = np.array([value for _, value in COLOR_PATCHES], dtype=np.uint8)
    return gray, train, holdout, named


def write_ppm(path, pixels):
    path.write_bytes(f"P6\n{len(pixels)} 1\n255\n".encode() + pixels.tobytes())


def linearize(pixels):
    x = pixels.astype(float) / 255
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def read_reference(path, count):
    width, height, rgb = read_ppm(path.read_bytes())
    if (width, height) != (count, 1):
        raise ValueError(f"expected a {count} × 1 reference rendered from this tool's chart")
    return np.frombuffer(rgb, dtype=np.uint8).reshape(-1, 3)


def fit_curve(gray, target_gray):
    knots = linearize(gray)[:, 0]
    desired = target_gray.mean(axis=1)
    monotone = np.maximum.accumulate(desired)
    indices = np.linspace(0, 1, CURVE_LEN)
    curve = np.rint(np.interp(indices, knots, monotone)).astype(np.uint8)
    return curve, monotone, knots


def fit_matrix(train, target, gray_codes, gray_inputs):
    # Invert the neutral curve to regress in its input domain. Exclude the ends,
    # where clipping and repeated output codes make that inverse ambiguous.
    distinct = np.unique(gray_codes)
    if len(distinct) < 8:
        raise ValueError("reference neutral ramp does not have enough distinct levels")
    centers = np.array([gray_inputs[gray_codes == value].mean() for value in distinct])
    pixels = linearize(train)
    basis = pixels[:, :2] - pixels[:, 2:3]
    channels = []
    for channel in target.T:
        mask = (channel > distinct[0] + 4) & (channel < distinct[-1] - 4)
        desired = np.interp(channel[mask], distinct, centers) - pixels[mask, 2]
        coefficients, _, rank, _ = np.linalg.lstsq(basis[mask], desired, rcond=None)
        if rank != 2:
            raise ValueError("reference training samples do not constrain the color matrix")
        q = np.rint(coefficients * MATRIX_SCALE).astype(int)
        channels.append([*q, MATRIX_SCALE - q.sum()])
    matrix = np.array(channels)
    if (matrix < -32768).any() or (matrix > 32767).any():
        raise ValueError("fitted matrix cannot be represented in the M9 signed 16-bit format")
    return matrix


def render(pixels, matrix, curve):
    mixed = linearize(pixels) @ (matrix.T / MATRIX_SCALE)
    indices = (mixed.clip(0, 1) * (CURVE_LEN - 1)).astype(int)
    return curve[indices]


def errors(candidate, reference):
    delta = np.abs(candidate.astype(int) - reference.astype(int))
    return {
        "mean_absolute_rgb_channel_error": round(float(delta.mean()), 2),
        "p95_max_channel_error_per_sample": round(float(np.percentile(delta.max(axis=1), 95)), 2),
        "max_channel_error": int(delta.max()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--chart", type=Path, help="write the RGB8 chart consumed by the reference renderer")
    actions.add_argument("--reference", type=Path, help="read the rendered RGB8 chart and fit the candidate")
    parser.add_argument("--compare", type=Path, help="optional additional rendering of the same chart")
    parser.add_argument("--candidate", type=Path, help="write the fitted rendering of the same chart")
    args = parser.parse_args()

    try:
        gray, train, holdout, named = chart_samples()
        samples = np.concatenate((gray, train, holdout, named))
        if args.chart:
            if args.compare or args.candidate:
                parser.error("--compare and --candidate require --reference")
            write_ppm(args.chart, samples)
            return

        reference = read_reference(args.reference, len(samples))
        train_end = len(gray) + len(train)
        holdout_end = train_end + len(holdout)
        gray_targets = reference[:len(gray)]
        fit_gray = ~np.isin(gray[:, 0], HOLDOUT_LEVELS)
        curve, gray_codes, gray_inputs = fit_curve(gray[fit_gray], gray_targets[fit_gray])
        matrix = fit_matrix(train, reference[len(gray):train_end], gray_codes, gray_inputs)
        targets = reference[train_end:holdout_end]
        prediction = render(holdout, matrix, curve)
        named_prediction = render(named, matrix, curve)
        result = {
            "matrix_s16_scale_8192": matrix.tolist(),
            "gray_max_channel_spread": int(np.ptp(gray_targets.astype(int), axis=1).max()),
            "training_rgb_count": len(train),
            "held_out_rgb_count": len(holdout),
            "matrix_shared_curve_vs_reference_rgb8": errors(prediction, targets),
            "named_samples_rgb8": {
                name: {"reference": expected.tolist(), "candidate": actual.tolist()}
                for (name, _), expected, actual in zip(COLOR_PATCHES, reference[holdout_end:], named_prediction)
            },
        }
        if args.compare:
            other = read_reference(args.compare, len(samples))
            result["additional_render_vs_reference_rgb8"] = errors(other[train_end:holdout_end], targets)
        if args.candidate:
            write_ppm(args.candidate, render(samples, matrix, curve))
        print(json.dumps(result, indent=2))
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
