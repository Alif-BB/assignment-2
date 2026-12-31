#!/bin/bash
# Usage: ./run.sh SCRIPT [NPROCS] [WHERE] [extra arguments for the script]
# WHERE = cluster (default) | spread | mac | server
SCRIPT=${1:?Usage: ./run.sh script.py [nprocs] [cluster|spread|mac|server] [script args]}
NP=${2:-12}
WHERE=${3:-cluster}
shift 3 2>/dev/null || shift $#

PATH=$HOME/openmpi4/bin:$PATH; MPIRUN=mpirun
PY=/opt/mpi-cluster/venv/bin/python
PREFIX=/home/alif/openmpi4
SERVER=10.207.154.243

# copy the latest .py files to both machines first
cd "$(dirname "$0")"
./deploy.sh > /dev/null || { echo "deploy.sh failed"; exit 1; }

# Keep the original benchmark shortcut, even when only --mode or --top is given.
if [ "$(basename "$SCRIPT")" = "wordcount.py" ]; then
  has_input=no
  for option in "$@"; do
    case "$option" in --file|--file=*) has_input=yes ;; esac
  done
  if [ "$has_input" = no ]; then
    set -- --file /opt/mpi-cluster/data/big.txt "$@"
  fi
fi

case $WHERE in
  mac)     CMD=($MPIRUN -np $NP) ;;
  server)  CMD=($MPIRUN --host $SERVER:$NP --prefix $PREFIX -np $NP) ;;
  cluster) CMD=($MPIRUN --hostfile $HOME/hosts --prefix $PREFIX -np $NP) ;;
  spread)  CMD=($MPIRUN --hostfile $HOME/hosts --prefix $PREFIX --map-by node -np $NP) ;;
  *) echo "WHERE must be cluster, spread, mac or server"; exit 1 ;;
esac

"${CMD[@]}" "$PY" "/opt/mpi-cluster/project/$(basename "$SCRIPT")" "$@"
