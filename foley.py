import argparse, importlib, os, subprocess, sys
from pathlib import Path

APP = Path(__file__).resolve().parent / "app"
sys.path.insert(0, str(APP))
from home import data_home


def main():
    parser = argparse.ArgumentParser(description="Sori Depot local sound browser")
    parser.add_argument("folder", nargs="?", help="Root folder for your sound effects")
    parser.add_argument("--choose", action="store_true", help="Choose a different library")
    parser.add_argument(
        "--ai",
        action="store_true",
        help="Download verified AI weights on first use and build indexes",
    )
    parser.add_argument(
        "--basic", action="store_true", help="Use the standard-library-only browser"
    )
    parser.add_argument("--map", action="store_true", help="Open the sound map (implies --ai)")
    parser.add_argument("--port", type=int, default=18763)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument(
        "--rescan",
        action="store_true",
        help="Verify models and run incremental analysis again, retrying skipped files",
    )
    parser.add_argument("--index-only", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Invalid port")
    if args.basic and (args.ai or args.map):
        parser.error("Use --basic or --ai/--map")
    home = data_home()
    last = home / "last-library.txt"
    folder = args.folder
    if not folder and not args.choose:
        folder = os.environ.get("FOLEY_ROOT") or (
            last.read_text(encoding="utf8") if last.is_file() else ""
        )
    if not folder or args.choose:
        try:
            from tkinter import Tk, filedialog

            window = Tk()
            window.withdraw()
            folder = filedialog.askdirectory(title="Sori Depot · 효과음 폴더 선택", mustexist=True)
            window.destroy()
        except Exception:
            folder = input("Audio folder: ").strip().strip('"')
    if not folder:
        return
    root = Path(folder).expanduser().resolve()
    if not root.is_dir():
        parser.error("Folder unavailable. Run with --choose or specify a directory.")
    os.environ.update(FOLEY_ROOT=str(root), FOLEY_HOME=str(home), PYTHONUTF8="1")
    from settings import base, assets

    ai = (
        args.ai
        or args.map
        or (not args.basic and (base / "ai.ready").is_file() and sys.prefix != sys.base_prefix)
    )

    def run(file):
        subprocess.run([sys.executable, "-u", str(APP / file)], check=True)

    from scan import scan

    digest = scan(force=args.rescan)
    if ai:
        try:
            # DLL 오류까지 잡으려면 설치 여부만 보지 않고 실제로 불러와야 한다.
            for name in (
                "onnxruntime",
                "soundfile",
                "numpy",
                "sklearn",
                "soxr",
                "tokenizers",
                "ctranslate2",
                "sentencepiece",
            ):
                importlib.import_module(name)
        except ImportError as e:
            raise SystemExit(f"{e}\nRun Setup-AI.cmd or install requirements.txt first.")
        from download import install
        from ucs_vectors import vector_path

        install(force=args.rescan)
        ready = base / "ai.ready"
        for file in [
            base / "catalog.json",
            assets / "models.json",
            assets / "ucs.csv",
            assets / "ucs_ko.json",
            *sorted(APP.glob("*.py")),
        ]:
            digest.update(file.read_bytes())
        required = ["sounds.sqlite", "clap.sqlite", "ucs.json", "map.json"]
        cached = (
            ready.is_file()
            and ready.read_bytes() == digest.digest()
            and all((base / name).is_file() for name in required)
        )
        if not vector_path().is_file():
            run("ucs_vectors.py")
        if cached and not args.rescan:
            print("Using cached AI index.")
        else:
            for task in ["analyze.py", "clap_index.py", "ucs.py", "soundmap.py"]:
                print("Indexing:", task, flush=True)
                run(task)
            ready.write_bytes(digest.digest())
    last.write_text(str(root), encoding="utf8")
    if not args.index_only:
        from server import serve

        serve(args.port, ai, args.map, not args.no_browser)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc))
