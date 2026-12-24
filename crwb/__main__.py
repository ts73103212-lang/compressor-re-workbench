"""python -m crwb で起動"""
import argparse, os, socket, threading, webbrowser


def main():
    a = argparse.ArgumentParser(description="圧縮機リバースエンジニアリング・ワークベンチ")
    a.add_argument("--port", type=int, default=8765)
    a.add_argument("--host", default="127.0.0.1", help="既定はこの PC からのみ接続可。認証機能はないため、公開する場合は社内の規定に従うこと")
    a.add_argument("--no-browser", action="store_true")
    o = a.parse_args()
    if o.host not in ("127.0.0.1", "localhost"):
        os.environ["CRWB_HOSTS"] = ",".join(filter(None, [os.environ.get("CRWB_HOSTS"), socket.gethostname(), o.host] + socket.gethostbyname_ex(socket.gethostname())[2]))
        print("注意: 他の PC から接続できる設定です。利用者の認証はありません。")
    port = o.port
    for _ in range(20):                                                   # 使用中なら次の番号を試す
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)):
                break
        port += 1
    u = f"http://127.0.0.1:{port}/"
    print(f"\n  起動しました: {u}\n  終了するには、この画面で Ctrl + C を押してください\n", flush=True)
    if not o.no_browser:
        threading.Timer(2.0, webbrowser.open, (u,)).start()
    import uvicorn
    uvicorn.run("crwb.app:app", host=o.host, port=port, log_level="warning")


if __name__ == "__main__":
    main()
