# MeetAssit

MeetAssit is our Phase I project for turning an English meeting recording into a short summary and minutes. We built it so you can check where a decision or task came from. Click its timestamp to see the line in the transcript and hear that part of the recording.

## Run it on the Mac

1. Open the MeetAssit folder  and double-click `Run MeetAssit.command`.
2. Leave the terminal open and go to [MeetAssit in your browser](http://127.0.0.1:8765).
3. Pick a sample or upload a recording, then click **Analyze recording**. The first run can take longer while the models load.

For a quick demo, pick **Design review · Confirmed outcome**. Open **Minutes** and click the timestamp beside the action due Friday. Try **Design review · Open proposals** next. This sample has suggestions and no final decision. You can also try a real meeting excerpt from the **AMI public meeting excerpts** group.

The app accepts WAV, MP3, M4A, FLAC, OGG, Opus, WebM, AAC and MP4 files with audio. The limit is 10 minutes and 80 MB per file. You can download the minutes as Markdown or save the full result as JSON.

If you're setting up a fresh Mac, run these commands from the project folder with Python 3.12 installed.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python setup_models.py
.venv/bin/python start.py
```

## Set up Windows x64

We checked that the Windows packages resolve offline. We still need to run the app on a Windows machine. The CPU runtime archive and Python 3.12 x64 wheels are in `setup/windows`.

Run these commands in PowerShell from the project folder.

```powershell
py -3.12 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install --no-index --find-links setup/windows/wheels -r requirements.txt
& .\.venv\Scripts\python.exe setup_models.py
& .\.venv\Scripts\python.exe start.py
```

If you copied the `.models` folder, the setup script reuses the model files and installs the Windows runtime. The models take about 2.5 GB. The script downloads any missing checkpoints. Windows may also need the Microsoft Visual C++ x64 runtime. Once the app starts, open [MeetAssit in your browser](http://127.0.0.1:8765).

## What we tested

We ran 50 recordings through the app's analysis code on a Mac. We used 30 scripted clips made with macOS voices to check decisions, tasks, owners and deadlines. We used 20 excerpts from the AMI Meeting Corpus to see how it handled real conversations.

The app found 23 of 24 decisions and all 24 actions in the scripted clips. It got 22 of the 24 action owners right. It produced a summary for 48 of the 50 recordings. We still check the audio before using the minutes as a meeting record, since the transcript can contain errors and speaker labels are estimates.

To repeat the evaluation, keep the app running and open a second terminal in this folder.

```sh
.venv/bin/python evaluation/evaluate.py --annotations evaluation/ami_public_manual_1.6.2.zip
```

Add `--match CONTROL-01` to run just the first scripted clip. Save a copy of the evaluation outputs first if you want to compare them with a new run. The evaluator writes results into the same folder.

| What you need | Where to find it |
|---|---|
| Audio files and details about each clip | `evaluation/audio/` and `evaluation/manifest.json` |
| Transcript, raw Qwen selections and minutes for each clip | `evaluation/results/` |
| Test totals and app checks | `evaluation/results.json` and `evaluation/verification.json` |
| Phase I report in Word and PDF | `report/` |

## Models and audio credits

We use Whisper small.en to transcribe speech and sherpa-onnx with pyannote segmentation and CAM++ to estimate who spoke when. Qwen2.5-3B-Instruct Q4_K_M chooses transcript lines for the summary and minutes. It runs locally through llama.cpp b7200 under the upstream Qwen Research license. We used the existing model weights and wrote our own prompt and checks for the selected lines. [Whisper model](https://huggingface.co/Systran/faster-whisper-small.en) · [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) · [Qwen model](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF) · [llama.cpp](https://github.com/ggml-org/llama.cpp/releases/tag/b7200)

The AMI audio and annotations are © AMI Consortium. We cut the clips from the published recordings and converted them to 16 kHz mono. The manifest lists the source recording and start time for each clip. The scripted recordings use original dialogues and macOS voices. [AMI corpus at the University of Edinburgh](https://groups.inf.ed.ac.uk/ami/download/) · [FluidInference mirror](https://huggingface.co/datasets/FluidInference/ami-corpus-mirror) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
