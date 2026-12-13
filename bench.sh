#!/bin/bash
FILE=${1:-/opt/mpi-cluster/data/big.txt}
PY=/opt/mpi-cluster/venv/bin/python
PROG=/opt/mpi-cluster/project/wordcount.py
PREFIX=/home/alif/openmpi4
SERVER=10.207.154.243
HOSTS=$HOME/hosts
OUT=results.csv
REPS=3

echo "label,ranks,rep,total_s,map_min_s,map_max_s,reduce_s,total_words,unique_words" > $OUT

run() {
  label=$1; shift
  for rep in $(seq 1 $REPS); do
    echo ">>> $label rep $rep"
    "$@" $PY $PROG --file $FILE --label $label --rep $rep | grep '^RESULT,' | sed 's/^RESULT,//' | tee -a $OUT
  done
}

echo ">>> warm-up (not recorded)"
mpirun --hostfile $HOSTS --prefix $PREFIX -np 12 $PY $PROG --file $FILE > /dev/null

for n in 1 2 4 8; do run mac mpirun -np $n; done
for n in 1 2 4; do run server mpirun --host $SERVER:$n --prefix $PREFIX -np $n; done
for n in 2 4 8 12; do run cluster mpirun --hostfile $HOSTS --prefix $PREFIX --map-by node -np $n; done

echo "Done. Results saved in $OUT"
