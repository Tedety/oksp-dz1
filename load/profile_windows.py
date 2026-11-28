"""Sample request-handling Python stacks while running the existing service."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import runpy
import sys
from threading import Thread
import time


def sample(start_file, output_file, duration, frequency):
    while not start_file.exists():
        time.sleep(0.1)
    stacks = Counter()
    taken = 0
    started = datetime.now(timezone.utc)
    deadline = time.monotonic() + duration
    while time.monotonic() < deadline:
        for frame in sys._current_frames().values():
            stack = []
            while frame is not None:
                code = frame.f_code
                module = frame.f_globals.get('__name__', '')
                stack.append((module, code.co_qualname, frame.f_lineno))
                if code.co_qualname == 'Handler.handle_request' and code.co_filename.endswith('app.py'):
                    stacks[tuple(reversed(stack))] += 1
                    break
                frame = frame.f_back
        taken += 1
        time.sleep(1 / frequency)
    result = {
        'start_utc': started.isoformat(),
        'end_utc': datetime.now(timezone.utc).isoformat(),
        'ticks': taken,
        'thread_samples': stacks.total(),
        'stacks': [{'frames': list(stack), 'count': count} for stack, count in stacks.most_common()],
    }
    output_file.write_text(json.dumps(result, indent=2), encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--start-file', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--duration', type=float, default=15)
    parser.add_argument('--frequency', type=float, default=50)
    args = parser.parse_args()
    if args.duration < 10 or args.frequency <= 0:
        parser.error('Use a sampling window of at least 10 seconds and a positive frequency.')
    Thread(target=sample, args=(args.start_file, args.output, args.duration, args.frequency), daemon=True).start()
    runpy.run_path(str(Path(__file__).resolve().parents[1] / 'app.py'), run_name='__main__')
