"""Run the production pipeline on the manifest and score against retained annotations."""
import argparse
import hashlib
import json
import math
import re
import statistics
import sys
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from pathlib import Path
from time import perf_counter

import numpy as np
from scipy.optimize import linear_sum_assignment

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from pipeline import analyze, complete_highlights, markdown, materialize

CATEGORIES = {"decisions": "decision", "actions": "action", "open_items": "open"}


def tokens(text):
    return re.findall(r"[a-z0-9]+", text.casefold().replace("’", "").replace("'", ""))


def word_errors(reference, predicted):
    expected, actual = tokens(reference), tokens(predicted)
    previous = list(range(len(expected) + 1))
    for i, word in enumerate(actual, 1):
        row = [i]
        for j, ref in enumerate(expected, 1):
            row.append(min(row[-1] + 1, previous[j] + 1, previous[j - 1] + (word != ref)))
        previous = row
    return previous[-1], len(expected)


def index_for(utterance, reference):
    def score(turn):
        overlap = max(0, min(turn["end"], utterance["end"]) - max(turn["start"], utterance["start"]))
        common = len(set(tokens(utterance["text"])) & set(tokens(turn["text"])))
        return overlap, common
    if not reference:
        return None
    idx = max(range(len(reference)), key=lambda index: score(reference[index]))
    return idx if score(reference[idx])[0] > .15 else None


def metrics_counts(predicted, expected):
    tp = len(predicted & expected)
    return {"tp": tp, "fp": len(predicted) - tp, "fn": len(expected) - tp}


def diarization_score(reference, predicted, seconds):
    """Framewise overlap-aware DER with 20 ms frames and zero collar."""
    def raster(items):
        ids = list(dict.fromkeys(row["speaker"] for row in items))
        data = np.zeros((len(ids), math.ceil(seconds * 50)), dtype=bool)
        for row in items:
            lo, hi = round(row["start"] * 50), round(row["end"] * 50)
            data[ids.index(row["speaker"]), max(0, lo):max(0, hi)] = True
        return ids, data

    ref_ids, ref = raster(reference)
    hyp_ids, hyp = raster(predicted)
    a, b = ref.sum(axis=0), hyp.sum(axis=0)
    matches = np.zeros(hyp.shape[1], dtype=int)
    speaker_map = {}
    if ref_ids and hyp_ids:
        correspondence = ref.astype(np.int32) @ hyp.T.astype(np.int32)
        ri, hi = linear_sum_assignment(correspondence, maximize=True)
        for i, j in zip(ri, hi):
            if correspondence[i, j]:
                matches += (ref[i] & hyp[j])
                speaker_map[hyp_ids[j]] = ref_ids[i]
    miss = int(np.maximum(a - b, 0).sum())
    false_alarm = int(np.maximum(b - a, 0).sum())
    confusion = int((np.minimum(a, b) - matches).sum())
    return {"miss": miss, "false_alarm": false_alarm, "confusion": confusion,
            "reference_frames": int(a.sum())}, speaker_map


def ami_reference(annotations, row):
    if not annotations:
        return None
    offset, seconds = row["start_in_recording_s"], row["duration_s"]
    meeting = row["recording_id"]
    words, turns = [], []
    with zipfile.ZipFile(annotations) as archive:
        for name in archive.namelist():
            if not re.search(rf"/{meeting}\.[A-Z]\.(?:words|segments)\.xml$", "/" + name):
                continue
            speaker = Path(name).name.split(".")[1]
            for element in ET.fromstring(archive.read(name)):
                start = element.get("starttime", element.get("transcriber_start"))
                end = element.get("endtime", element.get("transcriber_end"))
                if start is None or end is None:
                    continue
                start, end = float(start) - offset, float(end) - offset
                if name.endswith(".words.xml") and element.tag == "w" and 0 <= (start + end) / 2 < seconds:
                    words.append((start, element.text or ""))
                if name.endswith(".segments.xml") and end > 0 and start < seconds:
                    turns.append({"speaker": speaker, "start": max(0, start), "end": min(seconds, end)})
    return {"text": " ".join(word for _, word in sorted(words)), "turns": turns} if words and turns else None


def evaluate_item(row, result, annotations):
    transcript = result["transcript"]
    evidence = {turn["id"]: turn for turn in transcript}
    minutes = result["minutes"]
    detail = {key: row[key] for key in ("filename", "kind", "label", "sha256")}
    detail["duration_s"] = result["audio_seconds"]
    detail["models"] = result["models"]
    detail["timing"] = result["timing"]
    detail["withheld"] = len(result["withheld"])
    detail["speaker_count"] = len(set(t["speaker"] for t in result["speaker_turns"]))
    detail["entries"] = {key: len(items) for key, items in minutes.items()}
    detail["linked"] = sum(item["evidence_id"] in evidence and
                           evidence[item["evidence_id"]]["text"] == item["text"]
                           for items in minutes.values() for item in items)
    reference = ({"text": " ".join(t["text"] for t in row["turns"]), "turns": row["turns"]}
                 if row["kind"] == "Controlled" else ami_reference(annotations, row))
    if reference:
        errors, words = word_errors(reference["text"], " ".join(t["text"] for t in transcript))
        detail["wer"] = {"errors": errors, "words": words}
        detail["der"], speaker_map = diarization_score(reference["turns"], result["speaker_turns"], result["audio_seconds"])
    if row["kind"] != "Controlled":
        return detail, reference

    expected = row["turns"]
    comparison = {}
    matches = {}
    for key, label in {**CATEGORIES, "summary": "salient"}.items():
        selected = [index_for(evidence[item["evidence_id"]], expected) for item in minutes[key]]
        matches[key] = selected
        valid = {idx for idx in selected if idx is not None}
        target = {i for i, turn in enumerate(expected) if turn.get(label)}
        counts = metrics_counts(valid, target)
        counts["fp"] += sum(idx is None for idx in selected)
        comparison[key] = counts
    detail["matched_turns"] = matches
    detail["classification"] = comparison
    actions = []
    for item, idx in zip(minutes["actions"], matches["actions"]):
        if idx is None or not expected[idx].get("action"):
            continue
        mapped = speaker_map.get(item["owner"], item["owner"])
        actions.append({"reference_turn": idx, "owner_ok": mapped == expected[idx].get("owner"),
                        "due_ok": (item["due"] or "").casefold() == expected[idx].get("due", "").casefold()})
    detail["fields"] = actions
    return detail, reference


def rollup(rows):
    result = {}
    for kind in ("Controlled", "AMI"):
        subset = [r for r in rows if r["kind"] == kind]
        ok = [r for r in subset if "error" not in r]
        scores = {"recordings": len(subset), "completed": len(ok)}
        if not ok:
            result[kind] = scores
            continue
        scores["audio_seconds"] = round(sum(r["duration_s"] for r in ok), 3)
        scores["output_entries"] = dict(sum((Counter(r["entries"]) for r in ok), Counter()))
        scores["linked"] = sum(r["linked"] for r in ok)
        scores["withheld"] = sum(r["withheld"] for r in ok)
        scores["median_s"] = round(statistics.median(sum(r["timing"].values()) for r in ok), 3)
        scores["min_s"] = round(min(sum(r["timing"].values()) for r in ok), 3)
        scores["max_s"] = round(max(sum(r["timing"].values()) for r in ok), 3)
        scores["wer"] = dict(sum((Counter(r.get("wer", {})) for r in ok), Counter()))
        scores["der"] = dict(sum((Counter(r.get("der", {})) for r in ok), Counter()))
        scores["scored_speech_recordings"] = sum("wer" in r for r in ok)
        if kind == "Controlled":
            classes = (*CATEGORIES, "summary")
            scores["classification"] = {key: dict(sum((Counter(r["classification"][key]) for r in ok), Counter()))
                                        for key in classes}
            fields = [item for row in ok for item in row["fields"]]
            scores["fields"] = {key: sum(item[key] for item in fields) for key in ("owner_ok", "due_ok")}
            scores["fields"]["matched_actions"] = len(fields)
        result[kind] = scores
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--annotations", type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--match", default="")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--complete-summaries", action="store_true",
                        help="On resumed runs, run the summary-only prompt for unresolved windows")
    args = parser.parse_args()
    manifest = json.loads((HERE / "manifest.json").read_text())
    manifest = [row for row in manifest if args.match in row["filename"]]
    output = HERE / "results"
    output.mkdir(exist_ok=True)
    rows = []
    for row in manifest[:args.limit]:
        path = HERE / "audio" / row["filename"]
        result_path = output / (path.stem + ".json")
        try:
            if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
                raise ValueError("audio checksum mismatch")
            if args.resume and result_path.is_file():
                result = json.loads(result_path.read_text())["pipeline"]
                transcript = result["transcript"]
                windows = result.get("model_windows")
                if windows is None and len(transcript) <= 50:
                    windows = [result["model_choices"]]
                if windows is None:
                    raise ValueError("Older multi-window result requires fresh inference")
                if args.complete_summaries:
                    start = perf_counter()
                    complete_highlights(transcript, windows)
                    result["timing"]["llm_and_checks_s"] += round(perf_counter() - start, 3)
                result["model_windows"] = windows
                result["minutes"], result["model_choices"], result["withheld"] = materialize(transcript, windows)
            else:
                result = analyze(path)
            detail, reference = evaluate_item(row, result, args.annotations)
            record = {"recording": row, "pipeline": result, "metrics": detail, "reference": reference,
                      "markdown": markdown(path.name, result)}
            result_path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
            print(path.name, detail["entries"], round(sum(result["timing"].values()), 2), flush=True)
        except Exception as error:
            detail = {key: row[key] for key in ("filename", "kind", "label")}
            detail["error"] = repr(error)
            print(path.name, repr(error), flush=True)
        rows.append(detail)
        if not args.limit and not args.match:
            (HERE / "results.json").write_text(json.dumps({"totals": rollup(rows), "recordings": rows},
                                                          ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(rollup(rows), indent=2), flush=True)
    return int(any("error" in row for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
