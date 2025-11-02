import csv
from pathlib import Path
import sys

input_csv = Path(sys.argv[1])
csv_file = sys.argv[1]

# Output file names
output_labels = Path(csv_file.removesuffix(".csv") + "-labels.csv")
output_others = Path(csv_file.removesuffix(".csv") + "-data.csv")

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

    skip_indices = {col_index, other_col_index, return_col_index}

    # --- Step 3: Prepare containers for writing
    next_pid_rows = []
    other_rows = []

    # --- Step 4: Iterate over data rows
    for row in reader:
        if len(row) <= max(skip_indices):
            continue  # skip incomplete rows
        # next_pid value
        next_pid_value = row[col_index]
        next_pid_rows.append([next_pid_value])
        # other columns (everything except the excluded columns)
        other_row = [val for i, val in enumerate(row) if i not in skip_indices]
        other_rows.append(other_row)

# --- Step 5: Write the extracted next_pid column
with output_labels.open("w", newline="", encoding="utf-8") as outfile:
    writer = csv.writer(outfile)
    writer.writerow(["next_pid"])
    writer.writerows(next_pid_rows)

# --- Step 6: Write the remaining columns
with output_others.open("w", newline="", encoding="utf-8") as outfile:
    writer = csv.writer(outfile)
    # write header without the extracted column
    header_without_selected = [h for i, h in enumerate(header) if i not in skip_indices]
    writer.writerow(header_without_selected)
    writer.writerows(other_rows)

print(f"El archivo '{output_labels.name}' ha sido creado correctamente.")
print(
    f"El archivo '{output_others.name}' (sin las columnas next_pid, {other_target}, y {return_target}) ha sido creado correctamente."
)
