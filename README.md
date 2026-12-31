# Parallel word frequency analysis and keyword extraction using MPI

Rank the words in one UTF-8 plain-text document per run. Use an article, technical manual, transcript, novel, or another text file. The three novels in `data/` are optional benchmark inputs. The program never selects rules by filename, title, or author.

## Try a document

From this folder, use Python 3 to try the included technical README. The serial option uses only the standard library.

```sh
python3 wordcount.py --serial --file README.md --top 5
python3 wordcount.py --serial --file README.md --top 5 --stopwords examples/stopwords.txt
```

Replace `README.md` with your own path. Quote paths containing spaces. Export PDF, Word, or other formatted documents to UTF-8 plain text first. The program does not extract text from document formats.

For parallel execution, install MPI and mpi4py in the same environment on the participating hosts. For a local MPI run with four processes, use the following command.

```sh
mpiexec -n 4 python3 wordcount.py --file README.md --top 5
```

Use `--serial` only when running directly. For a single-process MPI comparison, launch one MPI process. Section 1 onwards describes the original Mac and Ubuntu deployment. Those scripts contain machine-specific addresses and paths. Check them before running on another network.

## Choose a filter

| Option                             | Words excluded from the ranking                                                                                                                                                      |
| ---------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Default or `--mode english`      | The 198 entries from the [NLTK English stopword list](https://github.com/nltk/nltk_data/blob/gh-pages/packages/corpora/stopwords.zip). This keeps terms such as `must` and `one`. |
| `--mode books`                   | The English list and 20 optional fiction terms, including `said`, `would`, `mr` and `mrs`.                                                                                   |
| `--stopwords FILE`               | Adds your own entries to the English or books filter.                                                                                                                                |
| `--mode custom --stopwords FILE` | Only the words in your file. Useful for other languages or when an English stopword matters.                                                                                         |
| `--mode all`                     | Nothing. Use this as the unfiltered comparison for the Unicode modes.                                                                                                                |
| `--mode legacy`                  | Nothing. Uses the original ASCII tokenizer to reproduce historical counts.                                                                                                           |

The built-in lists are in the Python file and need no downloads. The optional example in `examples/stopwords.txt` excludes two common file extensions. Put **one word per line** in a UTF-8 file. The loader skips blank lines, duplicate words, and lines beginning with `#`. It accepts a UTF-8 BOM, normalizes case and apostrophes, and reports the line number for invalid entries. Phrases and hyphenated entries are unsupported. Empty lists and custom lists combined with `all` or `legacy` give errors.

The Unicode modes count sequences of letters and allow internal apostrophes. Case is folded, accents are preserved, and curly apostrophes match straight ones. Digits, underscores and hyphens split tokens. Technical codes, formulas and markup can yield fragments. Languages without spaces or with complex combining marks may need a specialized tokenizer. Frequency provides clues about a topic. It does not establish the document's meaning or predict a label.

## Checks and output

- `Total words` and `unique` include every token before filtering. `Words after filtering` counts occurrences across all retained words, including those outside the displayed top N.
- Words with equal counts keep their first-occurrence order. An empty file and a file containing only stopwords produce distinct messages.
- Invalid options, unreadable files, malformed UTF-8 or conflicting machine copies cause a nonzero exit. Input files should stay unchanged for the duration of a job.
- Run `python3 -m unittest discover -s tests -v` from the extracted project for local tests. The tests use both general text and the included book editions.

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

| File                       | Purpose                                                                        |
| -------------------------- | ------------------------------------------------------------------------------ |
| `hello.py`               | Tiny test: every process prints its rank and machine name.                     |
| `wordcount.py`           | The word-count program (Map and Reduce).                                       |
| `deploy.sh`              | Copies every `.py` file to `/opt/mpi-cluster/project` on both machines.    |
| `run.sh`                 | Runs a `.py` file on the cluster without typing the long `mpirun` command. |
| `bench.sh`               | Runs the whole benchmark (1 machine vs 2 machines) and writes `results.csv`. |
| `update-hosts.sh`        | Rewrites `~/hosts` with the Mac's current IP address.                        |
| `data/`                  | Three optional books. Build `big.txt` locally using section 3.               |
| `results.csv`            | Historical measurements from the original tokenizer.                           |
| `examples/stopwords.txt` | An optional short custom list for the README.                                  |

---

## 3. One-time setup (summary)

The setup below describes the original cluster. Use your own hostnames, usernames, paths and slot counts. The `run.sh` helper deploys code over SSH even for its local Mac option. Direct Python and MPI commands above do not use that helper.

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

**6. Choose a dataset.** Put the same UTF-8 text file at the same absolute path on each machine. To reproduce the original workload, combine the Project Gutenberg editions of [War and Peace](https://www.gutenberg.org/ebooks/2600), [Pride and Prejudice](https://www.gutenberg.org/ebooks/1342) and [Moby Dick](https://www.gutenberg.org/ebooks/2701) supplied in this project. Run from the project folder and copy the result to both machines.

```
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

| Option               | Meaning                                                                        | Default                                                                                        |
| -------------------- | ------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------- |
| `--file PATH`      | Input text file at the same path on all participating machines.                | Required by Python. The cluster wrapper supplies `/opt/mpi-cluster/data/big.txt` if omitted. |
| `--mode MODE`      | Choose `english`, `books`, `custom`, `all` or `legacy`.              | `english`                                                                                    |
| `--stopwords FILE` | UTF-8 list on the rank 0 machine. Use an absolute path when distributing work. | No extra list                                                                                  |
| `--serial`         | Direct Python execution without MPI.                                           | Off                                                                                            |
| `--top N`          | How many of the most common words to print                                     | `10`                                                                                         |
| `--label TEXT`     | Tag written into the `RESULT,` line (used by `bench.sh`)                   | `test`                                                                                       |
| `--rep N`          | Repetition number written into the `RESULT,` line                            | `1`                                                                                          |

---

## 6. Running the benchmark

Deploy the same program on both hosts. The script writes `results.csv` or chooses a timestamped name if it already exists. Read the file named in its completion message. A failed run, invalid result line, or inconsistent totals stop the benchmark. A partial file is not a completed experiment. Compare timings within one tokenizer version.

```
./deploy.sh
./update-hosts.sh            # make sure ~/hosts has the Mac's current IP
caffeinate -i ./bench.sh     # keeps the Mac awake
```

For a fair test, keep the Mac plugged in and close heavy apps (browsers, video calls), because background load changes the timings.

To benchmark a different file, pass it as an argument. It must exist at the same path on both machines:

```
caffeinate -i ./bench.sh /opt/mpi-cluster/data/big.txt
```

`bench.sh` first does one unrecorded warm-up run, then repeats each of these 3 times:

| Setup (`label`)                              | Process counts |
| ---------------------------------------------- | -------------- |
| `mac` (Mac only)                             | 1, 2, 4, 8     |
| `server` (server only)                       | 1, 2, 4        |
| `cluster` (both machines, `--map-by node`) | 2, 4, 8, 12    |

That is 33 runs in total. Use the **average of the 3 repetitions** when comparing setups.

### Columns in `results.csv`

| Column                            | Meaning                                                                                                                                |
| --------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| `label`                         | `mac`, `server` or `cluster`                                                                                                     |
| `ranks`                         | Number of processes                                                                                                                    |
| `rep`                           | Repetition number (1 to 3)                                                                                                             |
| `total_s`                       | Elapsed seconds on rank 0 from counting through merging, including synchronization. Excludes startup, preflight, ranking and printing. |
| `map_min_s`, `map_max_s`      | Fastest and slowest process's counting time. A big gap means one machine finishes late.                                                |
| `reduce_s`                      | Time spent gathering and merging the dictionaries on rank 0.                                                                           |
| `total_words`, `unique_words` | Counts before filtering. These must match for the same input and tokenizer at every rank count.                                        |

---

## 7. Expected counts for the combined dataset

The three included books repeated 20 times give the following default output, omitting the machine-specific path and timings.

```
Top words (english):
  said              71060
  one               65580
  would             45620
  prince            37900
  could             37280
  pierre            35920
  man               34220
  like              29740
  time              29280
  old               26100
Words after filtering: 8960680   removed: 9441920
Total words: 18402600   unique: 27625
```

The Unicode tokenizer keeps accented names and contractions together. This changes the full word totals compared with the old tokenizer. The original `--mode legacy` totals are 18,803,280 words and 26,681 unique words.

---

## 8. How `wordcount.py` works

1. **Check the inputs.** Before starting the timer, all MPI ranks check file sizes. One process per distinct MPI processor name calculates a SHA-256 digest. This reads each host's file before timing and may warm its file cache. Use distinct hostnames and the same mounted file for all processes on a host.
2. **Split.** Each process takes a byte range. Adjacent processes move their shared cut forward to the same ASCII whitespace boundary so a split word belongs to one process. A process can receive an empty range.
3. **Count locally.** Each rank reads blocks of about 4 MB, extending to a safe boundary. A very long stretch without spaces can require a larger block and leave some ranks idle. The word counters also grow with vocabulary size.
4. **Synchronize.** Ranks exchange read errors before gathering counts. An invalid block causes a shared failure. Map timings include reading, decoding and counting.
5. **Merge.** Rank 0 gathers all local dictionaries in rank order and sums the frequencies. This can be a memory bottleneck for very large vocabularies. The CSV retains the original nine columns.
6. **Rank.** After timing, rank 0 removes stopwords from a copy of the counts before selecting the top N. Filtering changes which words are displayed. It does not reduce the dictionaries transmitted over MPI.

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
