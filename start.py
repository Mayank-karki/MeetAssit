"""Start the local llama.cpp model server and MeetAssit together."""
import os
import subprocess
import sys
from pathlib import Path
from time import monotonic, sleep
from urllib.request import urlopen

from pipeline import MODELS, ROOT

WEIGHTS = MODELS / "qwen2.5-3b-instruct-q4_k_m.gguf"


def main():
    filename = "llama-server.exe" if sys.platform == "win32" else "llama-server"
    candidates = [p for p in (MODELS / "llama").rglob(filename) if p.is_file()]
    manual = os.environ.get("MEETASSIT_LLAMA")
    binary = Path(manual) if manual else next(iter(candidates), MODELS / "llama" / filename)
    required = [binary, WEIGHTS, MODELS / "speaker.onnx", MODELS / "segmentation.onnx",
                MODELS / "whisper-small.en" / "model.bin"]
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        raise SystemExit("Model runtime is incomplete. Run setup_models.py. Missing: " + ", ".join(missing))
    model_port = os.environ.get("MEETASSIT_MODEL_PORT", "8091")
    endpoint = f"http://127.0.0.1:{int(model_port)}"
    os.environ["MEETASSIT_LLM_URL"] = endpoint
    threads = str(min(os.cpu_count() or 4, 6))
    command = [str(binary), "--model", str(WEIGHTS), "--host", "127.0.0.1", "--port", model_port,
               "--alias", "meetassit", "--ctx-size", "8192", "--parallel", "1", "--threads", threads,
               "--n-gpu-layers", "0", "--no-warmup"]
    log = ROOT / ".models" / "llama-server.log"
    log.parent.mkdir(exist_ok=True)
    with log.open("w") as log_file, subprocess.Popen(command, stdout=log_file, stderr=subprocess.STDOUT) as model:
        try:
            stop = monotonic() + 90
            while monotonic() < stop and model.poll() is None:
                try:
                    with urlopen(endpoint + "/health", timeout=1):
                        break
                except OSError:
                    sleep(.4)
            else:
                raise SystemExit(f"Model server did not start. See {log}")
            subprocess.run([sys.executable, str(ROOT / "server.py"), *sys.argv[1:]], check=True)
        except KeyboardInterrupt:
            pass
        finally:
            if model.poll() is None:
                model.terminate()
                try:
                    model.wait(8)
                except subprocess.TimeoutExpired:
                    model.kill()


if __name__ == "__main__":
    main()
