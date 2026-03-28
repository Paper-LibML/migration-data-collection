#!/usr/bin/env python3
"""Utilities to pad traces and generate training CSVs."""

from __future__ import annotations

import argparse
import csv
import random
from pathlib import Path
from collections import Counter
from typing import Counter as CounterType, List, Tuple


def analyze_csv(
    csv_path: Path,
) -> Tuple[List[str], int, int, CounterType[int], int, List[str]]:
    """Inspect the CSV and return header info plus metadata."""
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV not found: {csv_path}")

    with csv_path.open("r", newline="", encoding="utf-8", errors="ignore") as infile:
        reader = csv.reader(infile)
        try:
            header = next(reader)
        except StopIteration:
            raise ValueError(f"CSV is empty: {csv_path}")

        header_count = len(header)
        max_columns = header_count
        row_with_max = header
        row_number = 1
        column_counts: CounterType[int] = Counter()
        column_counts[header_count] += 1

        for idx, row in enumerate(reader, start=2):
            length = len(row)
            column_counts[length] += 1
            if length > max_columns:
                max_columns = length
                row_with_max = row
                row_number = idx

    return header, header_count, max_columns, column_counts, row_number, row_with_max


def output_labels_path(csv_path: Path) -> Path:
    """Return the path for the label CSV, inserting '-labels' before .csv."""
    if csv_path.suffix.lower() == ".csv":
        return csv_path.with_name(f"{csv_path.stem}-labels.csv")
    return csv_path.with_name(f"{csv_path.name}-labels.csv")


def output_features_path(csv_path: Path) -> Path:
    """Return the path for the feature CSV."""
    if csv_path.suffix.lower() == ".csv":
        return csv_path.with_name(f"{csv_path.stem}-features.csv")
    return csv_path.with_name(f"{csv_path.name}-features.csv")


def extend_header(header: List[str], max_columns: int) -> List[str]:
    """Extend the header with pid/vruntime pairs until reaching max_columns."""
    padded = list(header)
    pair_index = 1
    toggle = 0  # 0 -> pid, 1 -> vruntime
    while len(padded) < max_columns:
        if toggle == 0:
            padded.append(f"pid_{pair_index}")
            toggle = 1
        else:
            padded.append(f"vruntime_{pair_index}")
            toggle = 0
            pair_index += 1
    return padded[:max_columns]


def normalize(name: str) -> str:
    return name.replace(" ", "").replace("_", "").lower()


def find_column_index(header: List[str], target: str) -> int:
    idx = next((i for i, name in enumerate(header) if normalize(name) == target), None)
    if idx is None:
        raise ValueError(
            f"Could not find a column matching '{target}'. Headers found: {header}"
        )
    return idx

max_vruntime = 2**63 - 1


def pad_values(values: List[str], size: int) -> List[str]:
    if len(values) >= size:
        return values[:size]

    diff = size - len(values)
    if diff % 2 != 0:
        raise RuntimeError("Uneven padding")

    padding_pairs = diff // 2
    padding = []
    for _ in range(padding_pairs):
        padding.extend(["0", str(max_vruntime)])
    return values + padding


def split_row(row: List[str]) -> Tuple[List[str], str]:
    if not row:
        return [], ""
    return row[:-1], row[-1]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Pad trace CSVs and prepare artifacts for training"
    )
    parser.add_argument(
        "csv_path",
        help="Path to the CSV file that will be analyzed and padded",
    )
    parser.add_argument(
        "--target-columns",
        type=int,
        help="Pad rows to this many columns (default: detected max)",
    )
    parser.add_argument(
        "--analyze-only",
        action="store_true",
        help="Only show metrics without writing CSV outputs",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    csv_path = Path(args.csv_path)
    (
        header,
        header_count,
        max_columns,
        column_counts,
        row_number,
        row_with_max,
    ) = analyze_csv(csv_path)

    target_columns = max_columns
    if args.target_columns is not None:
        target_columns = max(max_columns, args.target_columns)

    if target_columns < 1:
        raise ValueError("Target column count must be at least 1")

    label_index = target_columns - 1

    print(f"Headers found: {header_count}")
    print(f"Maximum columns detected: {max_columns}")
    print(f"Column count distribution: {column_counts}")
    print(f"Row with most columns: {row_number}")
    print(row_with_max)
    print(f"Target columns for padding: {target_columns}")

    if args.analyze_only:
        return

    padded_header = extend_header(header, target_columns)
    if padded_header:
        padded_header[label_index] = "process_index"

    feature_header = padded_header[:label_index] if label_index > 0 else []
    feature_width = len(feature_header)
    skip_column_names = ["nextpid", "nextvruntime", "returnvalue", "comm"]
    skip_indices = set()
    for col_name in skip_column_names:
        skip_indices.add(find_column_index(feature_header, col_name))
    indices_to_keep = [i for i in range(feature_width) if i not in skip_indices]
    features_header = [feature_header[i] for i in indices_to_keep]

    pid_indices = {}
    vruntime_indices = {}
    for idx, name in enumerate(features_header):
        if name.startswith("pid_"):
            try:
                pid_num = int(name.split("_", 1)[1])
            except (IndexError, ValueError):
                continue
            pid_indices[pid_num] = idx
        elif name.startswith("vruntime_"):
            try:
                vr_num = int(name.split("_", 1)[1])
            except (IndexError, ValueError):
                continue
            vruntime_indices[vr_num] = idx
    pair_positions = [
        (pid_indices[n], vruntime_indices[n])
        for n in sorted(set(pid_indices) & set(vruntime_indices))
    ]

    labels_path = output_labels_path(csv_path)
    features_path = output_features_path(csv_path)

    with csv_path.open("r", newline="", encoding="utf-8", errors="ignore") as infile, labels_path.open(
        "w", newline="", encoding="utf-8"
    ) as labels_out, features_path.open(
        "w", newline="", encoding="utf-8"
    ) as features_out:
        reader = csv.reader(infile)
        next(reader, None)  # skip header
        label_writer = csv.writer(labels_out)
        feature_writer = csv.writer(features_out)
        label_writer.writerow(["process_index"])
        feature_writer.writerow(features_header)

        for row in reader:
            feature_values, label_value = split_row(row)
            padded_features = pad_values(feature_values, feature_width)
            selected_features = [padded_features[i] for i in indices_to_keep]
            new_label_value = label_value
            if pair_positions:
                pair_data = [
                    (pair_idx, selected_features[pid_idx], selected_features[vr_idx])
                    for pair_idx, (pid_idx, vr_idx) in enumerate(pair_positions)
                ]
                random.shuffle(pair_data)
                try:
                    target_pair_index = int(label_value)
                except (TypeError, ValueError):
                    target_pair_index = None
                new_target_index = None
                for dest_idx, (pid_idx, vr_idx) in enumerate(pair_positions):
                    original_idx, pid_val, vr_val = pair_data[dest_idx]
                    selected_features[pid_idx] = pid_val
                    selected_features[vr_idx] = vr_val
                    if (
                        target_pair_index is not None
                        and original_idx == target_pair_index
                    ):
                        new_target_index = dest_idx
                if new_target_index is not None:
                    new_label_value = str(new_target_index)
            label_writer.writerow([new_label_value])
            feature_writer.writerow(selected_features)

    print(f"Prepared label CSV: {labels_path}")
    print(f"Prepared feature CSV: {features_path}")


if __name__ == "__main__":
    main()
