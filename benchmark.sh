#!/usr/bin/env bash
# benchmark.sh — Scheduler stress workload for generating training data.
#
# Runs a mix of CPU-bound, sleep-heavy, and mixed tasks to force the
# scheduler to make many pick_next_entity decisions with diverse runqueue
# states.  Designed to be passed as the command to next_task.py:
#
#   python3 next_task.py -o out -- bash benchmark.sh
#
# Or used standalone (inside the VM after 'make run'):
#   bash /mnt/migration-data-collection/benchmark.sh
#
# Requires: stress-ng (apt install stress-ng)
# Duration: ~120 seconds

set -euo pipefail

DURATION=${BENCHMARK_DURATION:-120}
NCPU=$(nproc)

echo "=== sched-ml benchmark ==="
echo "CPUs: $NCPU  |  Duration: ${DURATION}s"
echo "Starting at: $(date)"

# ── Phase 1: Pure CPU (30s) ──────────────────────────────────────────────────
# Force scheduler to choose among N fully-runnable CPU-bound tasks.
echo "[$(date +%T)] Phase 1: CPU-bound tasks (${NCPU} workers, 30s)"
stress-ng --cpu "$NCPU" --timeout 30s --metrics-brief 2>/dev/null || true

# ── Phase 2: Mixed CPU + I/O (30s) ───────────────────────────────────────────
# Mixes runnable and blocked tasks; runqueue depth varies each cycle.
echo "[$(date +%T)] Phase 2: CPU + pipe I/O (30s)"
stress-ng --cpu "$((NCPU / 2 + 1))" \
          --pipe "$((NCPU / 2 + 1))" \
          --timeout 30s --metrics-brief 2>/dev/null || true

# ── Phase 3: Many short-lived tasks (30s) ────────────────────────────────────
# Forces frequent enqueue/dequeue, exercises deadline ordering.
echo "[$(date +%T)] Phase 3: Fork-heavy workload (30s)"
stress-ng --fork "$((NCPU * 4))" --timeout 30s --metrics-brief 2>/dev/null || true

# ── Phase 4: Timer + sleep mix (30s) ─────────────────────────────────────────
# Tasks that wake up periodically; tests scheduler with partially-eligible tasks.
echo "[$(date +%T)] Phase 4: Timer/sleep workload (30s)"
stress-ng --timer "$NCPU" \
          --sleep "$NCPU" \
          --timeout 30s --metrics-brief 2>/dev/null || true

echo "[$(date +%T)] Benchmark done."
