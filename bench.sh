#!/bin/bash
set -euo pipefail
if [ "$#" -gt 1 ]; then echo "Usage: ./bench.sh [input-file]" >&2; exit 2; fi
FILE=${1:-/opt/mpi-cluster/data/big.txt}
PY=/opt/mpi-cluster/venv/bin/python
PROG=/opt/mpi-cluster/project/wordcount.py
PREFIX=/home/alif/openmpi4
SERVER=10.207.154.243
HOSTS=$HOME/hosts
OUT=results.csv
if [ -e "$OUT" ]; then OUT="results-$(date +%Y%m%d-%H%M%S)-$$.csv"; fi
REPS=3
reference=

(set -C; echo "label,ranks,rep,total_s,map_min_s,map_max_s,reduce_s,total_words,unique_words" > "$OUT")

run() {
  label=$1; shift
  for rep in $(seq 1 $REPS); do
    echo ">>> $label rep $rep"
    row=$("$@" "$PY" "$PROG" --file "$FILE" --label "$label" --rep "$rep" |
      awk -F, -v expected="$label" -v ranks="$n" -v rep="$rep" '
        /^RESULT,/ {
          if (NF != 10 || $2 != expected || $3 != ranks || $4 != rep) exit 1
          for (i = 5; i <= 8; i++) if ($i !~ /^[0-9]+[.][0-9]+$/) exit 1
          if ($9 !~ /^[0-9]+$/ || $10 !~ /^[0-9]+$/) exit 1
          print substr($0, 8)
          seen++
        }
        END { if (seen != 1) exit 1 }') || {
      echo "Invalid or failed run at $label, $n ranks, repetition $rep. Incomplete output in $OUT" >&2
      exit 1
    }
    totals=$(printf '%s\n' "$row" | cut -d, -f8,9)
    if [ -n "$reference" ] && [ "$reference" != "$totals" ]; then
      echo "Word counts changed at $label, $n ranks, repetition $rep. Check input copies." >&2
      exit 1
    fi
    reference=$totals
    printf '%s\n' "$row" | tee -a "$OUT"
  done
}

echo ">>> warm-up (not recorded)"
mpirun --hostfile "$HOSTS" --prefix "$PREFIX" -np 12 "$PY" "$PROG" --file "$FILE" > /dev/null

for n in 1 2 4 8; do run mac mpirun -np $n; done
for n in 1 2 4; do run server mpirun --host $SERVER:$n --prefix $PREFIX -np $n; done
for n in 2 4 8 12; do run cluster mpirun --hostfile "$HOSTS" --prefix "$PREFIX" --map-by node -np $n; done

echo "Done. Results saved in $OUT"
