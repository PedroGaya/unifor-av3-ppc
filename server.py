import argparse
import asyncio
import pickle
import random
import time
import sys
import websockets

def parse_args():
    parser = argparse.ArgumentParser(description="Distributed matrix multiplication server")
    parser.add_argument("--host", default="localhost", help="Host to bind to (default: localhost)")
    parser.add_argument("--port", default=8765, type=int, help="Port to bind to (default: 8765)")
    parser.add_argument("--matrix-n", default=300,  type=int, help="Matrix dimension NxN (default: 300)")
    parser.add_argument("--stale-sec", default=10.0, type=float, help="Seconds before re-queuing an in-flight row (default: 10.0)")
    return parser.parse_args()

def make_matrices(n: int):
    rng = random.Random()
    A = [[rng.uniform(0, 10) for _ in range(n)] for _ in range(n)]
    B = [[rng.uniform(0, 10) for _ in range(n)] for _ in range(n)]
    return A, B

def progress_bar(done: int, total: int, width: int = 45) -> str:
    frac   = done / total if total else 0
    filled = int(width * frac)
    bar    = "█" * filled + "░" * (width - filled)
    pct    = frac * 100
    return f"[{bar}] {pct:5.1f}%  {done}/{total} rows"

class WorkManager:
    def __init__(self, A, B, stale_sec):
        self.A = A
        self.B = B
        self.n = len(A)
        self.stale_sec = stale_sec
        self._lock     = asyncio.Lock()
        self._pending  = list(range(self.n)) # rows not yet assigned
        self._inflight = {} # row -> (client_id, timestamp)
        self._done     = {} # row -> result row
        self._started  = None # monotonic time of first request received

    def is_complete(self) -> bool:
        return len(self._done) == self.n

    def progress(self):
        return len(self._done), self.n

    def wall_ms(self) -> float:
        return (time.monotonic() - self._started) * 1000 # type: ignore

    async def acquire_row(self, client_id: str):
        async with self._lock:
            if self._started is None:
                self._started = time.monotonic()
            self._reclaim_stale()
            if not self._pending:
                return None
            row = self._pending.pop(0)
            self._inflight[row] = (client_id, time.monotonic())
            return row

    async def submit_row(self, row: int, data: list):
        async with self._lock:
            self._inflight.pop(row, None)
            if row not in self._done:
                self._done[row] = data

    def result_matrix(self):
        return [self._done[i] for i in range(self.n)]

    def _reclaim_stale(self):
        now   = time.monotonic()
        stale = [
            row for row, (_, ts) in self._inflight.items()
            if now - ts > self.stale_sec and row not in self._done
        ]
        for row in stale:
            del self._inflight[row]
            self._pending.append(row)
            print(f"\n  Row {row} timed out - Is re-queued.", flush=True)

async def client_handler(ws, wm: WorkManager, connected: set):
    addr = ws.remote_address
    cid = f"{addr[0]}:{addr[1]}"
    connected.add(cid)
    print(f"\n  Client connected    [{cid}] (total: {len(connected)})", flush=True)

    try:
        async for raw in ws:
            msg = pickle.loads(raw)

            if msg["type"] == "request":
                if wm.is_complete():
                    await ws.send(pickle.dumps({"type": "done"}))
                    continue

                row = await wm.acquire_row(cid)
                if row is None:
                    await ws.send(pickle.dumps({"type": "wait"}))
                else:
                    await ws.send(pickle.dumps({
                        "type": "work",
                        "row": row,
                        "a_row": wm.A[row],
                        "b": wm.B,
                    }))

            elif msg["type"] == "result":
                row = msg["row"]
                data = msg["data"]  
                await wm.submit_row(row, data)
                done, total = wm.progress()
                print(f"\r  {progress_bar(done, total)}", end="", flush=True)
                if wm.is_complete():
                    print(f"\n\n     Done.\n  wall time: {wm.wall_ms():.0f}ms\n", flush=True)

    except websockets.exceptions.ConnectionClosed:
        pass
    finally:
        connected.discard(cid)
        print(f"\n  Client disconnected [{cid}] (total: {len(connected)})", flush=True)

async def main():
    args = parse_args()
    
    print(f"  Generating {args.matrix_n}x{args.matrix_n} matrices...", flush=True)
    A, B = make_matrices(args.matrix_n)
    wm = WorkManager(A, B, stale_sec=args.stale_sec)

    print(f"  {args.matrix_n} work units ready\n")
    print(f"  Listening on ws://{args.host}:{args.port}")
    print(f"  {progress_bar(0, args.matrix_n)}", end="", flush=True)

    connected: set[str] = set()

    async def handler(ws):
        await client_handler(ws, wm, connected)

    async with websockets.serve(handler, args.host, args.port):
        while not wm.is_complete():
            await asyncio.sleep(0.3)

    result = wm.result_matrix()
    preview = min(4, args.matrix_n)
    print(f"  Result matrix [{args.matrix_n}x{args.matrix_n}] - top-left {preview}x{preview} corner:")
    for r in result[:preview]:
        print("    " + "  ".join(f"{v:9.3f}" for v in r[:preview]))
    print()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nServer interrupted.")
        sys.exit(0)