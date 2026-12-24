"""重い計算を別プロセスで実行し、進捗の表示と中止に対応する"""
from __future__ import annotations
import multiprocessing as mp
import os, queue, threading, time, traceback, uuid

CTX = mp.get_context("spawn")
NPOOL = max(1, min(3, (os.cpu_count() or 2) - 1))


def _loop(conn):
    os.environ.setdefault("OMP_NUM_THREADS", "2" if (os.cpu_count() or 2) > 2 else "1")
    from . import tasks
    while True:
        try:
            m = conn.recv()
        except (EOFError, KeyboardInterrupt):
            return
        if m is None:
            return
        fn, kw = m
        last = [0.0]

        def say(f, s):
            t = time.time()
            if t - last[0] > .15 or f >= 1:
                last[0] = t
                conn.send(("p", float(f), str(s)))
        try:
            conn.send(("ok", getattr(tasks, fn)(progress=say, **kw), None))
        except ValueError as e:
            conn.send(("err", str(e), None))
        except MemoryError:
            conn.send(("err", "メモリが足りません。メッシュを粗くしてください", None))
        except Exception as e:
            conn.send(("err", f"計算中に問題が起きました（{type(e).__name__}: {str(e)[:160]}）", traceback.format_exc()))


def kill_tree(pid):
    import psutil
    try:
        q = psutil.Process(pid)
        for c in q.children(recursive=True) + [q]:
            try:
                c.kill()
            except psutil.Error:
                pass
    except psutil.Error:
        pass


class Worker(threading.Thread):
    def __init__(s, mgr):
        super().__init__(daemon=True)
        s.m, s.p, s.conn, s.job = mgr, None, None, None
        s.start()

    def spawn(s):
        s.conn, c = CTX.Pipe()
        s.p = CTX.Process(target=_loop, args=(c,), daemon=False)
        s.p.start()
        c.close()

    def run(s):
        s.spawn()
        while True:
            j = s.m.q.get()
            if j is None:
                kill_tree(s.p.pid)
                return
            if j["state"] == "cancelled":
                continue
            s.job = j
            j.update(state="running", started=time.time())
            try:
                s.conn.send((j["fn"], j["kw"]))
                while True:
                    r = s.conn.recv()
                    if r[0] == "p":
                        j["frac"], j["msg"] = r[1], r[2]
                        continue
                    if r[0] == "ok":
                        try:
                            j["result"] = j["done"](r[1]) if j["done"] else r[1]
                            j["state"] = "done"
                        except Exception as e:
                            j.update(state="error", error=f"結果を保存できませんでした: {e}")
                    else:
                        j.update(state="error", error=r[1])
                        if r[2]:
                            print(r[2], flush=True)
                    break
            except (EOFError, OSError):
                if j["state"] != "cancelled":
                    j.update(state="error", error="計算プロセスが停止しました（メモリ不足の可能性）。メッシュを粗くして再試行してください")
                s.p.join(2)
                s.spawn()
            j["ended"] = time.time()
            s.job = None


class Manager:
    def __init__(s, n=2):
        s.q = queue.Queue()
        s.jobs = {}
        s.w = [Worker(s) for _ in range(n)]

    def submit(s, fn, label, pid=None, done=None, **kw):
        for i in [k for k, j in s.jobs.items() if j.get("ended") and time.time() - j["ended"] > 3600]:
            s.jobs.pop(i, None)
        j = dict(id=uuid.uuid4().hex[:10], fn=fn, label=label, pid=pid, kw=kw, done=done, state="queued", frac=0.0, msg="順番待ち", t0=time.time())
        s.jobs[j["id"]] = j
        s.q.put(j)
        return s.view(j)

    def view(s, j):
        e = (j.get("ended") or time.time()) - j.get("started", time.time())
        return {k: j.get(k) for k in ("id", "label", "pid", "state", "frac", "msg", "error", "result", "fn")} | dict(sec=round(e, 1))

    def cancel(s, jid):
        j = s.jobs.get(jid)
        if not j or j["state"] in ("done", "error", "cancelled"):
            return
        run = j["state"] == "running"
        j.update(state="cancelled", msg="中止しました", ended=time.time())
        if run:
            for w in s.w:
                if w.job is j:
                    kill_tree(w.p.pid)

    def close(s):
        for w in s.w:
            if w.p:
                kill_tree(w.p.pid)
