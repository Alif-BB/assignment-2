#!/bin/bash
SERVER=10.207.154.243
mkdir -p /opt/mpi-cluster/project
cp ./*.py /opt/mpi-cluster/project/
ssh $SERVER 'mkdir -p /opt/mpi-cluster/project'
scp ./*.py $SERVER:/opt/mpi-cluster/project/
