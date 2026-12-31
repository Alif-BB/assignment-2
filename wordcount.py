"""Parallel frequency rankings for a single UTF-8 plain-text document."""

import argparse
import hashlib
import os
import re
import stat
import sys
import time
import unicodedata
from collections import Counter
from pathlib import Path

WORD_RE = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)*")
LEGACY_RE = re.compile(r"[a-z']+")
WHITESPACE = re.compile(rb"\s")
BLOCK = 4_000_000  # bytes per read, extended to the next safe boundary

# Frozen English list from the NLTK stopwords corpus (stopwords/english).
# https://github.com/nltk/nltk_data/blob/gh-pages/packages/corpora/stopwords.zip
# Keeping it here lets deploy.sh copy the entire program without an NLTK install.
ENGLISH = frozenset("""
a about above after again against ain all am an and any are aren aren't as at
be because been before being below between both but by can couldn couldn't
d did didn didn't do does doesn doesn't doing don don't down during each few
for from further had hadn hadn't has hasn hasn't have haven haven't having
he he'd he'll her here hers herself he's him himself his how i i'd if i'll
i'm in into is isn isn't it it'd it'll it's its itself i've just ll m ma me
mightn mightn't more most mustn mustn't my myself needn needn't no nor not
now o of off on once only or other our ours ourselves out over own re s same
shan shan't she she'd she'll she's should shouldn shouldn't should've so some
such t than that that'll the their theirs them themselves then there these
they they'd they'll they're they've this those through to too under until up
ve very was wasn wasn't we we'd we'll we're were weren weren't we've what
when where which while who whom why will with won won't wouldn wouldn't y
you you'd you'll your you're yours yourself yourselves you've
""".split())

# Optional fiction filter. No extra terms are removed in the default mode.
BOOKS = ENGLISH.union("""
chapter could would might must shall one said say says upon like mr mrs miss
much can't that's there's what's
""".split())
STOPWORDS = {"english": ENGLISH, "books": BOOKS, "custom": frozenset(),
             "all": frozenset(), "legacy": frozenset()}


def normalize(text):
    return unicodedata.normalize("NFC", text.casefold().replace("’", "'"))


def file_stamp(path):
    info = path.stat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"{path} is not a regular file")
    return info.st_size, info.st_mtime_ns, info.st_ino


def load_stopwords(path):
    """Read a UTF-8 list on rank 0. Reject ambiguous entries with a line number."""
    file_stamp(path)
    words = set()
    try:
        with path.open(encoding="utf-8-sig") as lines:
            for number, line in enumerate(lines, 1):
                word = normalize(line.strip())
                if not word or word.startswith("#"):
                    continue
                if not WORD_RE.fullmatch(word):
                    raise ValueError(f"{path}, line {number}: expected one word per line")
                words.add(word)
    except UnicodeDecodeError as error:
        raise ValueError(f"{path}: stopwords must be UTF-8 text") from error
    if not words:
        raise ValueError(f"{path}: stopword list contains no words")
    return frozenset(words)


def boundary(stream, offset):
    """Round a byte offset forward to whitespace, which cannot split UTF-8."""
    if offset == 0:
        return 0
    stream.seek(offset - 1)
    if stream.read(1).isspace():
        return offset
    while True:
        block = stream.read(65536)
        if not block:
            return stream.tell()
        match = WHITESPACE.search(block)
        if match:
            return stream.tell() - len(block) + match.end()


def read_blocks(path, rank, size):
    """Adjacent ranks compute the same cut, even for empty byte ranges."""
    with open(path, "rb") as stream:
        length = os.fstat(stream.fileno()).st_size
        if stream.read(5).startswith((b"%PDF-", b"PK\x03\x04")):
            raise ValueError(f"{path}: export the document as UTF-8 plain text first")
        pos = boundary(stream, rank * length // size)
        end = (rank + 1) * length // size
        while pos < end:
            stop = boundary(stream, min(pos + BLOCK, end))
            stream.seek(pos)
            data = stream.read(stop - pos)
            if stop <= pos or len(data) != stop - pos:
                raise ValueError(f"{path}: input changed during the read")
            if b"\0" in data:
                raise ValueError(f"{path}: NUL byte found, expected UTF-8 plain text")
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError as error:
                raise ValueError(f"{path}: invalid UTF-8 at byte {pos + error.start}") from error
            yield text
            pos = stop


def count_words(text, *, legacy=False):
    if legacy:
        return Counter(LEGACY_RE.findall(text.lower()))
    return Counter(WORD_RE.findall(normalize(text)))


def count_partition(path, rank, size, *, legacy=False):
    counts = Counter()
    for text in read_blocks(path, rank, size):
        counts.update(count_words(text, legacy=legacy))
    return counts


def ranked_counts(counts, mode, extra=frozenset()):
    """Remove stopwords before selecting the top N, preserving the raw totals."""
    stopwords = STOPWORDS[mode] | extra
    if not stopwords:
        return counts
    filtered = counts.copy()
    for word in stopwords:
        filtered.pop(word, None)
    return filtered


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--file", type=Path, required=True, help="UTF-8 plain text input")
    parser.add_argument("--top", type=int, default=10, help="number of words to display (default 10)")
    parser.add_argument("--mode", choices=STOPWORDS, default="english",
                        help="english (default): standard list, books: add fiction terms, "
                             "custom: your list alone, all: no filter, legacy: original ASCII count")
    parser.add_argument("--stopwords", type=Path, metavar="FILE",
                        help="one word per line, added to english/books or used alone with custom")
    parser.add_argument("--serial", action="store_true",
                        help="run directly without MPI, for single-process checks")
    parser.add_argument("--label", default="test", help="CSV benchmark label")
    parser.add_argument("--rep", type=int, default=1, help="benchmark repetition")
    args = parser.parse_args(argv)
    if args.top < 1 or args.rep < 1:
        parser.error("--top and --rep must be positive integers")
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", args.label):
        parser.error("--label must start with a letter or digit and use letters, digits, . - or _")
    if args.mode == "custom" and not args.stopwords:
        parser.error("--mode custom requires --stopwords FILE")
    if args.stopwords and args.mode in ("all", "legacy"):
        parser.error("--stopwords requires --mode english, books or custom")
    if args.serial and any(os.environ.get(k, "1") != "1" for k in
                           ("OMPI_COMM_WORLD_SIZE", "PMI_SIZE", "MPI_LOCALNRANKS")):
        parser.error("do not launch --serial under multiple MPI processes")
    return args


def checksum(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.digest()


def check_inputs(statuses):
    """All ranks receive identical statuses before any rank proceeds."""
    for rank, (message, _, _) in enumerate(statuses):
        if message:
            raise ValueError(f"rank {rank}: {message}")
    if len({length for _, length, _ in statuses}) != 1:
        raise ValueError("input sizes differ across ranks, check the file copies")
    if len({digest for _, _, digest in statuses if digest is not None}) > 1:
        raise ValueError("input contents differ across machines, check the file copies")


def run(args, mpi=None):
    comm = mpi.COMM_WORLD if mpi else None
    rank = comm.Get_rank() if mpi else 0
    size = comm.Get_size() if mpi else 1
    clock = mpi.Wtime if mpi else time.perf_counter
    hosts = comm.allgather(mpi.Get_processor_name()) if mpi else ["serial"]

    # Only rank 0 ranks the words. Other machines need no custom dictionary.
    extra = frozenset()
    error = digest = stamp = None
    try:
        stamp = file_stamp(args.file)
        if rank == 0 and args.stopwords:
            extra = load_stopwords(args.stopwords)
        # Read one copy per MPI host before timing, even for one-host runs.
        if mpi and hosts.index(hosts[rank]) == rank:
            digest = checksum(args.file)
    except (OSError, ValueError) as exc:
        error = str(exc)
    status = (error, stamp[0] if stamp else None, digest)
    check_inputs(comm.allgather(status) if mpi else [status])

    if mpi:
        comm.Barrier()
    start = clock()
    try:
        local = count_partition(args.file, rank, size, legacy=args.mode == "legacy")
        if file_stamp(args.file) != stamp:
            raise ValueError(f"{args.file}: file changed during processing")
    except (OSError, ValueError) as exc:
        error = str(exc)
    map_time = clock() - start

    # Synchronize failures too. A reader that failed must not strand its peers.
    errors = comm.allgather(error) if mpi else [error]
    for worker, message in enumerate(errors):
        if message:
            raise ValueError(f"rank {worker}: {message}")

    reduce_start = clock()
    parts = comm.gather(local, root=0) if mpi else [local]
    if rank == 0:
        counts = Counter()
        for part in parts:
            counts.update(part)
    end = clock()
    fastest = comm.reduce(map_time, op=mpi.MIN, root=0) if mpi else map_time
    slowest = comm.reduce(map_time, op=mpi.MAX, root=0) if mpi else map_time
    if rank != 0:
        return

    total_time, reduce_time = end - start, end - reduce_start
    total = sum(counts.values())
    ranked = ranked_counts(counts, args.mode, extra)
    print(f"Ranks: {size}   file: {args.file}")
    if mpi:
        print("Ranks by host:", dict(Counter(hosts)))
    print(f"Top words ({args.mode}):")
    if not ranked:
        print("  No words left after filtering." if counts else "  No words found.")
    for word, count in ranked.most_common(args.top):
        print(f"  {word:<12} {count:>10}")
    if extra:
        print(f"Custom list: {len(extra)} distinct entries")
    if STOPWORDS[args.mode] or extra:
        retained = sum(ranked.values())
        print(f"Words after filtering: {retained}   removed: {total - retained}")
    print(f"Total words: {total}   unique: {len(counts)}")
    print(f"Time: total {total_time:.2f}s | map {fastest:.2f}-{slowest:.2f}s | reduce {reduce_time:.2f}s")
    print(f"RESULT,{args.label},{size},{args.rep},{total_time:.3f},{fastest:.3f},"
          f"{slowest:.3f},{reduce_time:.3f},{total},{len(counts)}")


def main():
    args = parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    mpi = None
    if not args.serial:
        try:
            from mpi4py import MPI as mpi
        except (ImportError, RuntimeError, OSError) as exc:
            print(f"MPI unavailable: {exc}. Install mpi4py and MPI or run with --serial.",
                  file=sys.stderr)
            return 2
    try:
        run(args, mpi)
    except (OSError, ValueError) as exc:
        if mpi is None or mpi.COMM_WORLD.Get_rank() == 0:
            print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
