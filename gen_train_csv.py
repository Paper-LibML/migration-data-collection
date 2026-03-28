import csv
from pathlib import Path
import sys

input_csv = Path(sys.argv[1])
csv_file = sys.argv[1]

# Output file names
output_labels = Path(csv_file.removesuffix(".csv") + "-labels.csv")
output_features = Path(csv_file.removesuffix(".csv") + "-features.csv")

# Open the input CSV safely
with input_csv.open(newline="", encoding="utf-8", errors="ignore") as infile:
    reader = csv.reader(infile)

    # --- Step 1: Read and clean the header
    header = next(reader)
    clean_header = [h.strip().replace("\ufeff", "").lower() for h in header]

    # --- Step 2: Find the index of the next_pid column
    def normalize(name: str) -> str:
        return name.replace(" ", "").replace("_", "")

    target = "nextpid"
    col_index = next(
        (i for i, h in enumerate(clean_header) if normalize(h) == target), None
    )

    if col_index is None:
        raise ValueError(
            f"Could not find a column matching 'next_pid'. Headers found: {clean_header}"
        )

    other_target = "nextvruntime"
    other_col_index = next(
        (i for i, h in enumerate(clean_header) if normalize(h) == other_target), None
    )

    if other_col_index is None:
        raise ValueError(
            f"Could not find a column matching '{other_target}'. Headers found: {clean_header}"
        )

    return_target = "returnvalue"
    return_col_index = next(
        (i for i, h in enumerate(clean_header) if normalize(h) == return_target), None
    )

    if return_col_index is None:
        raise ValueError(
            f"Could not find a column matching '{return_target}'. Headers found: {clean_header}"
        )

    comm_target = "comm"
    comm_col_index = next(
        (i for i, h in enumerate(clean_header) if normalize(h) == comm_target), None
    )

    if comm_col_index is None:
        raise ValueError(
            f"Could not find a column matching '{comm_target}'. Headers found: {clean_header}"
        )

    expected_columns = 87
    if len(header) < expected_columns:
        padded_header = header + [
            f"column_{i + 1}" for i in range(len(header), expected_columns)
        ]
    else:
        padded_header = header[:expected_columns]

    label_col_index = expected_columns - 1
    label_column_name = padded_header[label_col_index]

    skip_indices = {
        col_index,
        other_col_index,
        return_col_index,
        comm_col_index,
        label_col_index,
    }
    skip_column_names = [padded_header[i] for i in range(expected_columns) if i in skip_indices]

    # --- Step 3: Prepare containers for writing
    label_rows = []
    feature_rows = []

    # --- Step 4: Iterate over data rows
    for row in reader:
        if len(row) < expected_columns:
            continue  # skip rows with missing columns
        trimmed_row = row[:expected_columns]
        # label value
        label_value = trimmed_row[label_col_index]
        label_rows.append([label_value])
        # other columns (everything except the excluded columns)
        feature_row = [
            val for i, val in enumerate(trimmed_row) if i not in skip_indices
        ]
        feature_rows.append(feature_row)

# --- Step 5: Write the extracted next_pid column
with output_labels.open("w", newline="", encoding="utf-8") as outfile:
    writer = csv.writer(outfile)
    writer.writerow([label_column_name])
    writer.writerows(label_rows)

# --- Step 6: Write the remaining columns
with output_features.open("w", newline="", encoding="utf-8") as outfile:
    writer = csv.writer(outfile)
    # write header without the extracted columns
    header_without_selected = [
        padded_header[i] for i in range(expected_columns) if i not in skip_indices
    ]
    writer.writerow(header_without_selected)
    writer.writerows(feature_rows)

print(
    f"El archivo '{output_labels.name}' ha sido creado correctamente con la columna '{label_column_name}'."
)
print(
    f"El archivo '{output_features.name}' (sin las columnas {', '.join(skip_column_names)}) ha sido creado correctamente."
)
