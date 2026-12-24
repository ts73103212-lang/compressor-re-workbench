"""初回は必要な部品を導入し、以後はすぐに起動する。start.bat / start.sh から呼ばれる"""
import hashlib, os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENV = Path(os.environ.get("CRWB_VENV") or ROOT / ".venv")
PY = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def main():
    if not (3, 12) <= sys.version_info[:2] <= (3, 13):
        sys.exit(f"Python 3.12 または 3.13 が必要です（今の版: {sys.version.split()[0]}）。https://www.python.org/ から導入してください。")
    req = ROOT / "requirements.txt"
    mark, h = VENV / ".installed", hashlib.sha256(req.read_bytes()).hexdigest()
    if not PY.exists():
        print("初回の準備をしています（5〜15 分、ディスク約 3.5 GB。社内ネットワークで失敗する場合は README の「導入できない時」を参照）")
        subprocess.check_call([sys.executable, "-m", "venv", str(VENV)])
    if not mark.exists() or mark.read_text(encoding="utf-8") != h:
        r = subprocess.call([str(PY), "-m", "pip", "install", "--disable-pip-version-check", "-r", str(req)])
        if r:
            sys.exit("必要な部品を導入できませんでした。上の表示と README の「導入できない時」を確認してください。")
        mark.write_text(h, encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONUTF8="1")
    try:
        sys.exit(subprocess.call([str(PY), "-m", "crwb", *sys.argv[1:]], cwd=ROOT, env=env))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
