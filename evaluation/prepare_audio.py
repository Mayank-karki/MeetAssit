"""Produce scripted test recordings and extract excerpts from downloaded AMI sources."""
import argparse
import hashlib
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

import imageio_ffmpeg
import numpy as np

HERE = Path(__file__).resolve().parent
AUDIO = HERE / "audio"
VOICES = [("Samantha", "Daniel"), ("Moira", "Rishi"), ("Daniel", "Karen"),
          ("Tessa", "Samantha"), ("Karen", "Aman"), ("Rishi", "Moira")]
TOPICS = [
    ("Design review", "interface design", "the compact layout", "prepare the screen mockups", "Friday", "the navigation diagram", "the high contrast option"),
    ("Lab planning", "the robotics lab", "the morning lab slot", "update the equipment list", "Tuesday", "the spare motors", "a second lab slot"),
    ("Release planning", "the software release", "a staged rollout", "write the release notes", "Wednesday", "the installer", "a public beta"),
    ("Fieldwork briefing", "the survey fieldwork", "the east entrance", "print the consent forms", "Thursday", "the route map", "the west entrance"),
    ("Library workshop", "the training workshop", "the library meeting room", "send the attendance sheet", "Monday", "the slides", "a video recording"),
    ("Data review", "the data review", "the smaller export", "check the sample records", "Saturday", "the archive", "an additional dataset"),
]
PATTERNS = ["Confirmed outcome", "Open proposals", "Named assignment",
            "Reversed outcome", "Shared task"]


def turns_for(topic, pattern):
    _, context, outcome, task, due, concern, alternate = topic
    turns = [(0, f"We are meeting to review {context}.", {}, True),
             (1, f"The main issue today is {concern}.", {}, False)]
    if pattern == 0:
        turns += [(0, f"We have decided to use {outcome}.", {"decision": True}, True),
                  (1, f"I will {task} by {due}.", {"action": True, "owner": 1, "due": due}, True),
                  (0, "We can stop here for today.", {}, False)]
    elif pattern == 1:
        turns += [(0, f"We could consider {alternate}.", {"open": True}, True),
                  (1, f"Should we ask someone to {task}?", {"open": True}, True),
                  (0, "No decision was made and we have not assigned any tasks.", {}, False)]
    elif pattern == 2:
        turns += [(0, f"Our final decision is to use {outcome}.", {"decision": True}, True),
                  (0, f"Maya will {task} by {due}.", {"action": True, "owner": "Maya", "due": due}, True),
                  (1, "There is no other task for this meeting.", {}, False)]
    elif pattern == 3:
        turns += [(0, f"We approved {alternate} yesterday.", {"reversed": True}, False),
                  (1, f"That was canceled. We have now decided to use {outcome}.", {"decision": True}, True),
                  (1, f"I will {task}.", {"action": True, "owner": 1}, True)]
    else:
        turns += [(1, f"We approved {outcome}.", {"decision": True}, True),
                  (0, f"The team will {task} by {due}.", {"action": True, "due": due}, True),
                  (1, f"We might look at {alternate} next month.", {"open": True}, False)]
    return turns


def ffmpeg(*args, **kwargs):
    return subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-v", "error", *args],
                          check=True, **kwargs)


def fingerprint(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def synthetic_one(job):
    domain, pattern = job
    topic = TOPICS[domain]
    filename = f"CONTROL-{domain * 5 + pattern + 1:02d}.wav"
    file = AUDIO / filename
    gap = 11200
    offset = gap
    clips = [np.zeros(gap, dtype="<i2")]
    turns = []
    with TemporaryDirectory(prefix="meetassit-speech-") as tmp:
        aiff = Path(tmp) / "voice.aiff"
        for speaker, line, gold, salient in turns_for(topic, pattern):
            subprocess.run(["/usr/bin/say", "-v", VOICES[domain][speaker], "-r",
                            str(163 + domain * 3), "-o", str(aiff), line],
                           check=True, capture_output=True)
            output = ffmpeg("-i", str(aiff), "-ac", "1", "-ar", "16000", "-f", "s16le", "-",
                            capture_output=True).stdout
            audio = np.frombuffer(output, dtype="<i2")
            if len(audio) < 1000 or np.max(np.abs(audio.astype(np.int32))) < 25:
                raise RuntimeError("macOS voice output is empty")
            # Remove long synthesis padding while keeping quiet consonants.
            audible = np.flatnonzero(np.abs(audio.astype(np.int32)) > 45)
            audio = audio[max(0, audible[0] - 960):audible[-1] + 1280]
            clips.extend([audio, np.zeros(gap, dtype="<i2")])
            turns.append({"start": offset / 16000, "end": (offset + len(audio)) / 16000,
                          "speaker": speaker, "text": line, "salient": salient, **gold})
            offset += len(audio) + gap
    import wave
    with wave.open(str(file), "wb") as out:
        out.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        out.writeframes(np.concatenate(clips).tobytes())
    return {"filename": filename, "label": f"{topic[0]} · {PATTERNS[pattern]}",
            "kind": "Controlled", "sha256": fingerprint(file), "duration_s": offset / 16000,
            "voices": VOICES[domain], "turns": turns}


def real(source):
    records = {}
    for path in sorted(source.iterdir()):
        if path.suffix not in {".wav", ".rm"}:
            continue
        meeting = path.name.split(".")[0]
        if meeting in records:
            continue
        offset, length = 35, 55
        filename = f"AMI-{meeting}.wav"
        target = AUDIO / filename
        try:
            ffmpeg("-ss", str(offset), "-i", str(path), "-t", str(length), "-ac", "1",
                   "-ar", "16000", "-map_metadata", "-1", "-y", str(target), capture_output=True)
            import wave
            with wave.open(str(target), "rb") as wav:
                duration = wav.getnframes() / wav.getframerate()
            if duration < length - 1:
                target.unlink()
                continue
        except (subprocess.CalledProcessError, OSError):
            continue
        records[meeting] = {
            "filename": filename, "label": f"AMI {meeting} · 00:35–01:30", "kind": "AMI",
            "sha256": fingerprint(target), "duration_s": duration, "recording_id": meeting,
            "start_in_recording_s": offset, "license": "CC BY 4.0",
            "source": f"https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/{meeting}/audio/",
        }
    return list(records.values())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--controlled", action="store_true")
    parser.add_argument("--ami-source", type=Path)
    args = parser.parse_args()
    AUDIO.mkdir(exist_ok=True)
    path = HERE / "manifest.json"
    records = json.loads(path.read_text()) if path.exists() else []
    if args.controlled:
        if sys.platform != "darwin":
            parser.error("The controlled fixtures are generated using macOS voices.")
        jobs = [(domain, pattern) for domain in range(len(TOPICS)) for pattern in range(len(PATTERNS))]
        with ThreadPoolExecutor(max_workers=3) as pool:
            controlled = list(pool.map(synthetic_one, jobs))
        records = [row for row in records if row["kind"] != "Controlled"] + controlled
    if args.ami_source:
        records = [row for row in records if row["kind"] != "AMI"] + real(args.ami_source)
    path.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n")
    print(f"Prepared {len(records)} recordings", flush=True)


if __name__ == "__main__":
    main()
