import argparse
import re
from collections import Counter

from mpi4py import MPI

WORD_RE = re.compile(r"[a-z']+")
BLOCK = 4_000_000  # characters counted per step, keeps memory use low


def read_chunk(path, rank, size):
    """Return the bytes this rank is responsible for.

    The file is cut into `size` equal byte ranges. A word belongs to the
    rank whose range contains the word's first byte, so no word is split
    or counted twice.
    """
    with open(path, "rb") as f:
        f.seek(0, 2)
        file_size = f.tell()
        start = rank * file_size // size
        end = (rank + 1) * file_size // size

        if start > 0:
            f.seek(start - 1)
            if not f.read(1).isspace():
                # we landed in the middle of a word; the previous rank owns it
                while True:
                    b = f.read(1)
                    if not b or b.isspace():
                        break
        else:
            f.seek(0)

        pos = f.tell()
        if pos >= end:
            return b""
        data = f.read(end - pos)

        # finish the last word if our range ends in the middle of one
        tail = bytearray()
        if not data[-1:].isspace():
            while True:
                b = f.read(1)
                if not b or b.isspace():
                    break
                tail += b
        return data + bytes(tail)


def count_words(text):
    counts = Counter()
    i, n = 0, len(text)
    while i < n:
        j = min(i + BLOCK, n)
        while j < n and not text[j].isspace():
            j += 1
        counts.update(WORD_RE.findall(text[i:j]))
        i = j
    return counts


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", required=True)
    parser.add_argument("--label", default="test")
    parser.add_argument("--rep", type=int, default=1)
    parser.add_argument("--top", type=int, default=10)
    args = parser.parse_args()

    comm = MPI.COMM_WORLD
    rank = comm.Get_rank()
    size = comm.Get_size()

    comm.Barrier()
    t_start = MPI.Wtime()

    # MAP: every rank reads its own slice and counts the words in it
    chunk = read_chunk(args.file, rank, size)
    local_counts = count_words(chunk.decode("utf-8", errors="ignore").lower())
    map_time = MPI.Wtime() - t_start

    comm.Barrier()  # wait for the slowest rank
    t_reduce = MPI.Wtime()

    # REDUCE: rank 0 collects every rank's counts and merges them
    all_counts = comm.gather(local_counts, root=0)
    total_counts = None
    if rank == 0:
        total_counts = Counter()
        for c in all_counts:
            total_counts.update(c)
    reduce_time = MPI.Wtime() - t_reduce
    total_time = MPI.Wtime() - t_start

    map_min = comm.reduce(map_time, op=MPI.MIN, root=0)
    map_max = comm.reduce(map_time, op=MPI.MAX, root=0)

    if rank == 0:
        total_words = sum(total_counts.values())
        print(f"Ranks: {size}   file: {args.file}")
        print("Top words:")
        for word, count in total_counts.most_common(args.top):
            print(f"  {word:<12}{count:>10}")
        print(f"Total words: {total_words}   unique: {len(total_counts)}")
        print(f"Time: total {total_time:.2f}s | map {map_min:.2f}-{map_max:.2f}s | reduce {reduce_time:.2f}s")
        print(f"RESULT,{args.label},{size},{args.rep},{total_time:.3f},{map_min:.3f},{map_max:.3f},{reduce_time:.3f},{total_words},{len(total_counts)}")


if __name__ == "__main__":
    main()
