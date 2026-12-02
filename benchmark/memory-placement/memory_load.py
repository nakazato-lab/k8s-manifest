"""Keep host MemAvailable near a target by touching anonymous memory."""
import mmap
import os
import time

CHUNK = 16 * 1024 * 1024
target = int(float(os.environ['TARGET_GIB']) * 1024**3)
tolerance = int(float(os.getenv('TOLERANCE_MIB', '128')) * 1024**2)
max_bytes = int(float(os.getenv('MAX_ALLOC_MIB', '6000')) * 1024**2)
interval = float(os.getenv('INTERVAL_SECONDS', '1'))
chunks = []


def available():
    with open('/host/proc/meminfo', encoding='ascii') as f:
        for line in f:
            if line.startswith('MemAvailable:'):
                return int(line.split()[1]) * 1024
    raise RuntimeError('MemAvailable missing from host /proc/meminfo')


while True:
    free = available()
    if free > target + tolerance and (len(chunks) + 1) * CHUNK <= max_bytes:
        block = mmap.mmap(-1, CHUNK)
        block[:] = b'\0' * CHUNK
        chunks.append(block)
    elif free < target - tolerance and chunks:
        chunks.pop().close()
    print(f'available_gib={free / 1024**3:.3f} allocated_mib={len(chunks) * 16}', flush=True)
    time.sleep(interval)
