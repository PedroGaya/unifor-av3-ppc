import asyncio
import pickle
import sys
import time
import websockets

SERVER_URI = sys.argv[1] if len(sys.argv) > 1 else "ws://localhost:8765"
RETRY_DELAY = 0.5

def dot_row(a_row: list, B: list) -> list:
    cols = len(B[0])
    k = len(a_row)
    return [sum(a_row[i] * B[i][j] for i in range(k)) for j in range(cols)]

async def run():
    print(f"Connecting to {SERVER_URI} …", flush=True)

    try:
        async with websockets.connect(SERVER_URI) as ws:
            print("Connected. Waiting for work...\n", flush=True)
            rows_done = 0

            while True:
                await ws.send(pickle.dumps({"type": "request"}))
                raw = await ws.recv()
                msg = pickle.loads(raw) # type: ignore

                if msg["type"] == "done":
                    print(f"\n  Server complete.  Rows computed by this client: {rows_done}")
                    break

                if msg["type"] == "wait":
                    print(" All rows in-flight, waiting...", flush=True)
                    await asyncio.sleep(RETRY_DELAY)
                    continue

                if msg["type"] == "work":
                    row = msg["row"]
                    a_row = msg["a_row"]
                    B = msg["b"]
                    n = len(B)

                    print(f"    Acquired row {row:>4d}",
                          end="", flush=True)

                    t0 = time.perf_counter()
                    result = dot_row(a_row, B)
                    elapsed = time.perf_counter() - t0

                    print(f"  done  ({elapsed*1000:.1f} ms)", flush=True)
                    rows_done += 1

                    await ws.send(pickle.dumps({
                        "type": "result",
                        "row":  row,
                        "data": result,
                    }))

    except (ConnectionRefusedError, OSError):
        print(f"Could not connect to {SERVER_URI}")
        print(f"Is server.py running?")
        sys.exit(1)
    except websockets.exceptions.ConnectionClosed as exc:
        print(f"\nConnection closed by server  ({exc.code})")


if __name__ == "__main__":
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        print("\nClient interrupted.")
        sys.exit(0)