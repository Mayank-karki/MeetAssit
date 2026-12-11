"""Download the same checkpoint and compatible llama.cpp builds on a fresh machine."""
import os
import platform
import shutil
import stat
import tarfile
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen

os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
from huggingface_hub import hf_hub_download, snapshot_download

ROOT = Path(__file__).resolve().parent / ".models"
LLAMA_VERSION = "b7200"
HF = "qwen2.5-3b-instruct-q4_k_m.gguf"
RELEASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
EMBED = "3dspeaker_speech_campplus_sv_en_voxceleb_16k.onnx"
SEGMENTATION = "sherpa-onnx-pyannote-segmentation-3-0"
RUNTIMES = {("Darwin", "arm64"): "macos-arm64", ("Darwin", "x86_64"): "macos-x64",
            ("Windows", "amd64"): "win-cpu-x64"}


def download(url, target):
    if target.is_file():
        return
    print(f"Downloading {target.name}", flush=True)
    part = target.with_suffix(target.suffix + ".partial")
    with urlopen(Request(url, headers={"User-Agent": "MeetAssit"}), timeout=90) as source, part.open("wb") as sink:
        shutil.copyfileobj(source, sink)
    part.replace(target)


def install_runtime(platform_name):
    executable = "llama-server.exe" if platform_name[0] == "Windows" else "llama-server"
    if any(p.is_file() for p in (ROOT / "llama").rglob(executable)):
        return
    runtime = RUNTIMES.get(platform_name)
    if not runtime:
        raise SystemExit("This platform needs a prebuilt llama-server. See README.md.")
    name = f"llama-{LLAMA_VERSION}-bin-{runtime}.zip"
    with TemporaryDirectory(prefix="meetassit-models-") as tmp:
        bundle = ROOT.parent / "setup" / "windows" / name
        if not bundle.is_file():
            bundle = Path(tmp) / name
            download(f"https://github.com/ggml-org/llama.cpp/releases/download/{LLAMA_VERSION}/{name}", bundle)
        destination = ROOT / "llama" / runtime
        with zipfile.ZipFile(bundle) as archive:
            for info in archive.infolist():
                target = archive.extract(info, destination)
                mode = info.external_attr >> 16
                if platform_name[0] == "Darwin" and not info.is_dir() and mode & stat.S_IXUSR:
                    Path(target).chmod(mode & 0o777)


def main():
    ROOT.mkdir(exist_ok=True)
    install_runtime((platform.system(), platform.machine().lower()))
    if not all((ROOT / "whisper-small.en" / name).is_file()
               for name in ("model.bin", "config.json", "tokenizer.json", "vocabulary.txt")):
        snapshot_download("Systran/faster-whisper-small.en", local_dir=ROOT / "whisper-small.en",
                          allow_patterns=["*.bin", "*.json", "*.txt"])
    if not (ROOT / HF).is_file():
        hf_hub_download("Qwen/Qwen2.5-3B-Instruct-GGUF", HF, local_dir=ROOT)
    download(f"{RELEASE}/speaker-recongition-models/{EMBED}", ROOT / "speaker.onnx")
    if not (ROOT / "segmentation.onnx").is_file():
        with TemporaryDirectory(prefix="meetassit-diarization-") as tmp:
            target = Path(tmp) / f"{SEGMENTATION}.tar.bz2"
            download(f"{RELEASE}/speaker-segmentation-models/{target.name}", target)
            with tarfile.open(target) as archive:
                with archive.extractfile(f"{SEGMENTATION}/model.onnx") as file:
                    part = ROOT / "segmentation.onnx.partial"
                    with part.open("wb") as sink:
                        shutil.copyfileobj(file, sink)
                    part.replace(ROOT / "segmentation.onnx")
    print("Models are ready. Run python start.py.")


if __name__ == "__main__":
    main()
