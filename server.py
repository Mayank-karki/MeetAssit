"""Serve the MeetAssit browser interface and a local audio analysis endpoint."""
import argparse
import json
import mimetypes
import re
import shutil
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlparse

from pipeline import FORMATS, InputError, ModelError, ROOT, analyze, markdown

AUDIO = ROOT / "evaluation" / "audio"
MAX_UPLOAD = 80 * 1024 * 1024
STATIC = {"/": "index.html", "/app.js": "app.js", "/style.css": "style.css"}
PORT = 8765
BUSY = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def send_data(self, data, mime, status=200, headers=None):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        for key, value in (headers or {}).items():
            self.send_header(key, str(value))
        self.end_headers()
        self.wfile.write(data)

    def json(self, value, status=200):
        return self.send_data(json.dumps(value, ensure_ascii=False).encode(),
                              "application/json; charset=utf-8", status)

    def asset(self, path, mime):
        content = path.read_bytes()
        byte_range = self.headers.get("Range")
        match = re.fullmatch(r"bytes=(\d+)-(\d*)", byte_range or "")
        if match:
            start = int(match[1])
            end = min(int(match[2]) if match[2] else len(content) - 1, len(content) - 1)
            if start > end:
                return self.send_data(b"", mime, 416, {"Content-Range": f"bytes */{len(content)}"})
            return self.send_data(content[start:end + 1], mime, 206, {
                "Content-Range": f"bytes {start}-{end}/{len(content)}", "Accept-Ranges": "bytes"})
        return self.send_data(content, mime, headers={"Accept-Ranges": "bytes"})

    def do_GET(self):
        route = urlparse(self.path).path
        if route in STATIC:
            path = ROOT / "static" / STATIC[route]
            return self.asset(path, mimetypes.guess_type(path.name)[0] or "text/plain")
        if route == "/api/samples":
            manifest = ROOT / "evaluation" / "manifest.json"
            records = json.loads(manifest.read_text()) if manifest.exists() else []
            examples = [{"name": row["filename"], "label": row["label"], "kind": row["kind"]}
                        for row in records if (AUDIO / row["filename"]).is_file()]
            return self.json(examples)
        if route.startswith("/samples/"):
            name = unquote(route.removeprefix("/samples/"))
            if re.fullmatch(r"[A-Za-z0-9_-]+\.wav", name) and (AUDIO / name).is_file():
                return self.asset(AUDIO / name, "audio/wav")
        self.json({"error": "Page not found."}, 404)

    def do_POST(self):
        if self.path != "/api/analyze":
            return self.json({"error": "Page not found."}, 404)
        origin = self.headers.get("Origin")
        if origin and origin not in {f"http://127.0.0.1:{self.server.server_port}",
                                     f"http://localhost:{self.server.server_port}"}:
            return self.json({"error": "Only this local app can submit audio."}, 403)
        raw_length = self.headers.get("Content-Length", "")
        length = int(raw_length) if raw_length.isdigit() and len(raw_length) < 10 else 0
        name = Path(unquote(self.headers.get("X-Audio-Name", "audio.wav")).replace("\\", "/")).name
        suffix = Path(name).suffix.lower()
        if suffix not in FORMATS or not 0 < length <= MAX_UPLOAD:
            return self.json({"error": "Choose a supported audio file below 80 MB."}, 400)
        if not BUSY.acquire(blocking=False):
            return self.json({"error": "An analysis is already running. Try again when it completes."}, 409)
        try:
            with TemporaryDirectory(prefix="meetassit-audio-") as directory:
                self.connection.settimeout(55)
                incoming = Path(directory) / f"recording{suffix}"
                with incoming.open("wb") as file:
                    remaining = length
                    while remaining:
                        block = self.rfile.read(min(remaining, 256 * 1024))
                        if not block:
                            raise InputError("The upload ended early. Try again.")
                        file.write(block)
                        remaining -= len(block)
                result = analyze(incoming)
                return self.json({"name": name, **result, "markdown": markdown(name, result)})
        except InputError as error:
            return self.json({"error": str(error)}, 422)
        except ModelError as error:
            return self.json({"error": str(error)}, 503)
        except TimeoutError:
            return self.json({"error": "The upload timed out. Try again."}, 408)
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception as error:
            self.log_error("Analysis failed: %s", error)
            return self.json({"error": "Analysis failed. Check the local server and its model files."}, 500)
        finally:
            BUSY.release()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args()
    address = ("127.0.0.1", args.port)
    with ThreadingHTTPServer(address, Handler) as server:
        print(f"MeetAssit is ready at http://127.0.0.1:{args.port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
