
# Parallel Word Count with MPI (CST435 Assignment 2)

A word-frequency counter written in Python with **mpi4py**, used to compare performance on **one machine** versus **two machines** (a MacBook and a Linux server) connected over a network.

It uses data parallelism in the MapReduce style:

- **Map:** the input file is cut into equal byte ranges, one per MPI process. Each process counts the words in its own range.
- **Reduce:** process 0 collects every process's counts and merges them into one total.

The program prints the most common words, the total word count, and the time spent in each phase.

---

## 1. Cluster layout

|                         | Mac (launches the jobs)                  | Server                         |
| ----------------------- | ---------------------------------------- | ------------------------------ |
| Hardware                | MacBook Air, Apple M2, 8 cores           | Old laptop, Intel i5, 8 GB RAM |
| OS                      | macOS                                    | Ubuntu Server                  |
| Hostname                | `Mohds-MacBook-Air-2.local`            | `alifvs`                     |
| IP address              | `10.207.203.131` (can change)          | `10.207.154.243`             |
| MPI slots               | 8                                        | 4                              |
| Open MPI 4.1.8 location | `/Users/mohdalifridzuanahmad/openmpi4` | `/home/alif/openmpi4`        |

The two usernames differ, so the Python interpreter, program and data must live at the **same absolute path on both machines**. That path is `/opt/mpi-cluster`:

```
/opt/mpi-cluster/
├── venv/      Python virtual environment with mpi4py and numpy
├── project/   copies of the .py files (deploy.sh keeps these up to date)
└── data/      big.txt, the input file
```

All jobs are started from the Mac. The server only runs the processes it is given.

---

## 2. Files in the project folder

| File                | Purpose                                                                        |
| ------------------- | ------------------------------------------------------------------------------ |
| `hello.py`        | Tiny test: every process prints its rank and machine name.                     |
| `wordcount.py`    | The word-count program (Map and Reduce).                                       |
| `deploy.sh`       | Copies every `.py` file to `/opt/mpi-cluster/project` on both machines.    |
| `run.sh`          | Runs a `.py` file on the cluster without typing the long `mpirun` command. |
| `bench.sh`        | Runs the whole benchmark (1 machine vs 2 machines) and writes `results.csv`. |
| `update-hosts.sh` | Rewrites `~/hosts` with the Mac's current IP address.                        |
| `data/`           | The downloaded books and the combined `big.txt`.                             |
| `results.csv`     | Benchmark output (created by `bench.sh`).                                    |

---

## 3. One-time setup (summary)

These steps are already done on this cluster. They are listed so the setup can be repeated.

**1. SSH from the Mac to the server without a password.** Create a key with `ssh-keygen -t ed25519`, then `ssh-copy-id`. Because the usernames differ, add this to `~/.ssh/config` on the Mac:

```
Host 10.207.154.243
    User alif
```

**2. Build the same Open MPI version on both machines.** Open MPI 4.1.8 was built from source on both. Mixing the Homebrew/apt packages with source builds caused version mismatch errors, so both machines use the same tarball.

On the Mac:

```
curl -LO https://download.open-mpi.org/release/open-mpi/v4.1/openmpi-4.1.8.tar.bz2
tar xf openmpi-4.1.8.tar.bz2
cd openmpi-4.1.8
./configure --prefix=$HOME/openmpi4 --disable-mpi-fortran --enable-heterogeneous
make -j8
make install
```

On the server, use the same commands but with `--with-hwloc=internal` added to `configure` and `make -j4`. The extra option makes the server use the same bundled hwloc library as the Mac. Without it, the two machines failed to launch with a `Data unpack had inadequate space` error.

**3. Put the build on the PATH.**

Mac, in `~/.zshrc`:

```
export PATH=$HOME/openmpi4/bin:$PATH
```

Server, as the **first two lines** of `~/.bashrc` (they must be at the top, because Ubuntu's `.bashrc` stops reading early for non-interactive sessions):

```
export PATH=$HOME/openmpi4/bin:$PATH
export LD_LIBRARY_PATH=$HOME/openmpi4/lib:$LD_LIBRARY_PATH
```

**4. Create the shared folder and Python environment on both machines.** The `--no-binary` option forces mpi4py to be built against the Open MPI above.

```
sudo mkdir -p /opt/mpi-cluster
sudo chown $USER /opt/mpi-cluster
python3 -m venv /opt/mpi-cluster/venv
/opt/mpi-cluster/venv/bin/pip install --no-binary=mpi4py mpi4py numpy
```

**5. Create the hosts file** `~/hosts` on the Mac (first line is the Mac, second is the server):

```
10.207.203.131 slots=8
10.207.154.243 slots=4
```

**6. Build the dataset** in the project folder, then copy it to both machines:

```
mkdir data && cd data
curl -L -o book1.txt https://www.gutenberg.org/cache/epub/2600/pg2600.txt
curl -L -o book2.txt https://www.gutenberg.org/cache/epub/1342/pg1342.txt
curl -L -o book3.txt https://www.gutenberg.org/cache/epub/2701/pg2701.txt
cd ..
for i in $(seq 1 20); do cat data/book1.txt data/book2.txt data/book3.txt; done > data/big.txt

mkdir -p /opt/mpi-cluster/data
cp data/big.txt /opt/mpi-cluster/data/
ssh 10.207.154.243 'mkdir -p /opt/mpi-cluster/data'
scp data/big.txt 10.207.154.243:/opt/mpi-cluster/data/
```

This gives a file of about 100 MB (*War and Peace*, *Pride and Prejudice* and *Moby Dick* from Project Gutenberg, repeated 20 times). Every process reads its slice from its own machine's copy, so no file data crosses the network during a run.

---

## 4. Quick start

Open a **new terminal window**, go to the project folder, and check the setup:

```
mpirun --version                    # must say Open MPI 4.1.8
ssh 10.207.154.243 hostname         # must print: alifvs, with no password prompt
cat ~/hosts                         # first line must be the Mac's current IP
```

If the Mac's IP has changed, run `./update-hosts.sh`.

Then run the tests:

```
./run.sh hello.py                   # 12 processes, expect Rank 0 to Rank 11, split across both machines
./run.sh wordcount.py               # 12 processes on both machines, using big.txt
```

---

## 5. Running programs with `run.sh`

```
./run.sh SCRIPT [NPROCS] [WHERE] [extra arguments for the script]
```

| Argument   | Meaning                              | Default     |
| ---------- | ------------------------------------ | ----------- |
| `SCRIPT` | A `.py` file in the project folder | required    |
| `NPROCS` | Number of MPI processes              | `12`      |
| `WHERE`  | Where to run them (see below)        | `cluster` |

`WHERE` options:

| Value       | Behaviour                                                                                     |
| ----------- | --------------------------------------------------------------------------------------------- |
| `cluster` | Both machines. Fills the Mac's 8 slots first, then uses the server.                           |
| `spread`  | Both machines. Deals processes out alternately between them, so small runs use both machines. |
| `mac`     | Mac only.                                                                                     |
| `server`  | Server only.                                                                                  |

Examples:

```
./run.sh wordcount.py                 # 12 processes, both machines
./run.sh wordcount.py 1 mac           # 1 process on the Mac (the single-machine baseline)
./run.sh wordcount.py 8 mac           # 8 processes on the Mac only
./run.sh wordcount.py 4 server        # 4 processes on the server only
./run.sh wordcount.py 4 spread        # 4 processes, 2 per machine
./run.sh wordcount.py 12 cluster --file /opt/mpi-cluster/data/other.txt --top 20
```

`run.sh` copies your latest `.py` files to both machines before every run, so edits take effect immediately.

### Options of `wordcount.py`

| Option           | Meaning                                                              | Default                                    |
| ---------------- | -------------------------------------------------------------------- | ------------------------------------------ |
| `--file PATH`  | Input text file. Must exist at this path on **both** machines. | required (`run.sh` supplies `big.txt`) |
| `--top N`      | How many of the most common words to print                           | `10`                                     |
| `--label TEXT` | Tag written into the `RESULT,` line (used by `bench.sh`)         | `test`                                   |
| `--rep N`      | Repetition number written into the `RESULT,` line                  | `1`                                      |

---

## 6. Running the benchmark

```
./update-hosts.sh            # make sure ~/hosts has the Mac's current IP
caffeinate -i ./bench.sh     # about 5 minutes; keeps the Mac awake
cat results.csv
```

For a fair test, keep the Mac plugged in and close heavy apps (browsers, video calls), because background load changes the timings.

To benchmark a different file, pass it as an argument. It must exist at the same path on both machines:

```
caffeinate -i ./bench.sh /opt/mpi-cluster/data/bigger.txt
```

`bench.sh` first does one unrecorded warm-up run, then repeats each of these 3 times:

| Setup (`label`)                              | Process counts |
| ---------------------------------------------- | -------------- |
| `mac` (Mac only)                             | 1, 2, 4, 8     |
| `server` (server only)                       | 1, 2, 4        |
| `cluster` (both machines, `--map-by node`) | 2, 4, 8, 12    |

That is 33 runs in total. Use the **average of the 3 repetitions** when comparing setups.

### Columns in `results.csv`

| Column                            | Meaning                                                                                 |
| --------------------------------- | --------------------------------------------------------------------------------------- |
| `label`                         | `mac`, `server` or `cluster`                                                      |
| `ranks`                         | Number of processes                                                                     |
| `rep`                           | Repetition number (1 to 3)                                                              |
| `total_s`                       | Total time in seconds, the main number for speedup                                      |
| `map_min_s`, `map_max_s`      | Fastest and slowest process's counting time. A big gap means one machine finishes late. |
| `reduce_s`                      | Time to merge the results on process 0                                                  |
| `total_words`, `unique_words` | The answer. These must be identical in every row.                                       |

---

## 7. Example output

```
Ranks: 12   file: /opt/mpi-cluster/data/big.txt
Top words:
  the            1086340
  and             653140
  to              517500
  of              514500
  a               349680
  in              306740
  he              265360
  that            259320
  his             236380
  was             217800
Total words: 18803280   unique: 26681
Time: total 2.73s | map 1.27-1.50s | reduce 1.22s
RESULT,test,12,1,2.731,1.268,1.505,1.222,18803280,26681
```

**Correctness check:** for the 100 MB `big.txt`, every run must report `Total words: 18803280` and `unique: 26681`, no matter how many processes or machines are used. If the numbers change, the file splitting has a bug.

---

## 8. How `wordcount.py` works

1. **Split.** With `P` processes and a file of `N` bytes, process `r` takes bytes `r*N/P` up to `(r+1)*N/P`. A word belongs to the process whose range contains the word's first byte. A process that starts in the middle of a word skips ahead to the next boundary, and a process whose range ends in the middle of a word reads on to finish it. This way no word is split or counted twice.
2. **Map.** Each process lowercases its text, extracts words with the regular expression `[a-z']+`, and counts them in a `Counter`.
3. **Barrier.** All processes wait for the slowest one, so the reduce time is measured on its own.
4. **Reduce.** Process 0 collects the `Counter` from every process with `comm.gather` and adds them together.
5. **Timing.** `MPI.Wtime()` measures the total, map and reduce phases. The fastest and slowest map times are collected with `comm.reduce`.

---

## 9. Troubleshooting

| Symptom                                                                                        | Likely cause and fix                                                                                                                                                                                                          |
| ---------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `ssh: connect to host ... port 22: Connection refused`                                       | The server is asleep, SSH is not running, or its IP changed. Wake it, then check `ping 10.207.154.243` and `ssh 10.207.154.243 hostname`. On the server: `systemctl status ssh` and `ip a`.                           |
| Error output mentions `prted` or `prterun`                                                 | The terminal is using Open MPI 5.x. Open a **new** terminal window and check that `mpirun --version` says 4.1.8.                                                                                                      |
| `Data unpack had inadequate space ... plm_base_launch_support.c`                             | The two Open MPI builds use different hwloc libraries. Rebuild the server with `--with-hwloc=internal`. `ompi_info \| grep "MCA hwloc"` should print `hwloc201` on both machines.                                        |
| `Connection refused`, a timeout or `Permission denied` naming an IP that is not the server | The Mac's IP changed. Run `./update-hosts.sh`.                                                                                                                                                                              |
| `ModuleNotFoundError: No module named 'mpi4py'`                                              | mpi4py is missing on the machine named in the error. Reinstall it in `/opt/mpi-cluster/venv` with `--no-binary=mpi4py`.                                                                                                   |
| The run hangs                                                                                  | Click **Allow** if macOS asks about incoming connections, and check the Mac's firewall. As a fallback, add `--mca btl_tcp_if_include 10.207.0.0/16 --mca oob_tcp_if_include 10.207.0.0/16` to the `mpirun` command. |
| `No such file or directory` for the data file                                                | `big.txt` is missing on one machine. Check with `ls -lh /opt/mpi-cluster/data/big.txt` and `ssh 10.207.154.243 'ls -lh /opt/mpi-cluster/data/big.txt'`.                                                                 |
| Output does not change after editing a `.py` file                                            | You ran `mpirun` directly without copying the file. Use `./run.sh` (it deploys first) or run `./deploy.sh`.                                                                                                             |
| `Both a prefix was supplied to mpirun and the absolute path to mpirun was given`             | A harmless warning. `run.sh` avoids it by using plain `mpirun` with the PATH set.                                                                                                                                         |

## 10. When the network changes

- **The Mac's IP changes:** run `./update-hosts.sh`. Nothing on the server needs to change.
- **The server's IP changes:** replace the old address everywhere on the Mac:
  ```
  sed -i '' 's/OLD-IP/NEW-IP/g' ~/hosts ~/.ssh/config deploy.sh run.sh bench.sh update-hosts.sh
  ```
  Then check that `ssh NEW-IP hostname` prints `alifvs` with no password prompt.
