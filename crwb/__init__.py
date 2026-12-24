__version__ = "1.0.0"


def _follow_parent():
    """計算用の子プロセスを、本体が消えた時（窓を閉じた・強制終了した時）に一緒に終わらせる"""
    import multiprocessing as mp
    import os
    import threading
    p = mp.parent_process()
    if p is not None:
        def watch():
            p.join()
            os._exit(1)
        threading.Thread(target=watch, daemon=True).start()


_follow_parent()
