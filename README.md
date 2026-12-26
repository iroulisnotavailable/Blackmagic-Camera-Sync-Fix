# Blackmagic Camera Sync Fix

**English** · [简体中文](README.zh-CN.md)

Check a folder of MOV clips for audio and video that play one after the other or drift apart over time. The tool uses the audio track as a reference and writes corrected copies without re-encoding either track. Everything runs locally.

This project grew out of a recording problem with Blackmagic Camera on iPhone. It is independent of Blackmagic Design.

## Is this the right fix?

Try it if your editor appears to show a silent clip but the MOV still contains an audio track, or if the picture ends while the sound continues. The tool expects one video track and one audio track with readable timing information.

**Keep your originals and test one clip first.** The correction assumes that the picture and sound captured the same interval and that the speed difference stayed constant. It cannot restore missing audio. Intentional delays, slow motion and drift that changes throughout a take need separate review. The output contains only the selected video and audio tracks. Timecode, other tracks and camera metadata may be lost.

## Quick start on Windows

1. Extract the project ZIP. Install [Python 3.10 or later](https://www.python.org/downloads/windows/) with Tk and [FFmpeg](https://ffmpeg.org/download.html) with ffprobe. No additional Python packages are required.
2. In a new terminal, check that `python --version`, `ffmpeg -version` and `ffprobe -version` each print a version. If the last two commands fail, add the folder containing both executables (usually `bin`) to your user Path and reopen the terminal.
3. Double-click `Start.cmd` and select a folder containing one test clip. Choose **No** for subfolders and **No** when asked whether to write corrected copies.
4. Open `report.csv` in the new `BM_result_*` folder. If the clip is marked `split` or `drift` and the symptoms fit, run the tool again. Choose **Yes** at the final prompt.
5. Open the new `*_sync.mov` copy in your editor. Check a visible sound cue such as a clap or a spoken word near the beginning, middle and end. Before processing a batch, set aside intentional speed effects and make room for the copies.

## Read the report

The `decision` column describes the input. The `result` column tells you what the tool did. A report-only run can show both `drift` and `unchanged` for the same clip.

| Column | Value | Meaning |
| --- | --- | --- |
| `decision` | `ok` | No obvious timing mismatch was detected. |
| `decision` | `split` | One track starts near the end of the other. |
| `decision` | `drift` | The track durations differ enough to suggest a speed mismatch. |
| `decision` | `review_offset` | Check the start offset manually. The tool skips this clip. |
| `decision` | `review_duration` | A track is too short or the duration ratio is outside the supported range. |
| `result` | `unchanged` | No copy was written. |
| `result` | `written` | A copy passed the file checks. Verify sync by playing it back. |
| `result` | `error` | Check the `detail` column for the cause. |

The report contains filenames. Error messages may include local paths. Check both before sharing it.

## How timing correction works

Suppose a video track ends after **91.875 seconds**, while its audio lasts **100 seconds**. To make the picture last 100 seconds, the tool slows it down. It leaves the audio speed unchanged.

| Quantity | Calculation | What it controls |
| --- | --- | --- |
| Playback speed (`video_speed`) | 91.875 ÷ 100 = **0.91875×** | How fast the picture plays relative to the source |
| Timestamp multiplier (`-itsscale`) | 100 ÷ 91.875 ≈ **1.08844** | How far apart the video frames are scheduled |

The two numbers are reciprocals. A frame that originally appeared 45.9375 seconds into the picture now appears at 50 seconds.

The tool reads each track’s start time and duration with ffprobe. FFmpeg shifts each track’s start to zero, scales only the video timestamps and copies both encoded streams. It does not interpolate frames.

**Why 0.9185–0.9195?** The original affected clips had similar duration ratios despite very different start offsets. For clips not already classified as `split`, an offset over 0.5 seconds normally triggers manual review. A ratio in this observed range lets the tool continue checking for drift. Each clip gets its own calculated speed. The range alone cannot establish the cause of the recording problem.

### What the checks verify

The tool checks that both output tracks start within 80 ms of zero, that their starts and durations agree within 80 ms, and that the audio duration stays within 80 ms of the original. It also compares codecs and, when available from the source, frame counts.

**The 80 ms limit applies to track timing.** The tool does not match mouth movements to speech. A file can pass these checks and still look out of sync during playback.

## Command line

From the project folder, replace `clips` and `results` with your paths. Run one command at a time.

```sh
# Report only
python sync_mov.py "clips"

# Write copies for split and drift candidates
python sync_mov.py "clips" --fix

# Include subfolders and choose a separate output location
python sync_mov.py "clips" --recursive --fix --output "results"
```

Each run that finds MOV files creates a new `BM_result_*` folder. Scanning a parent folder skips previous result folders. Run `python -m unittest -v` to test the detection rules and a locally generated sample without using personal footage.

## License

[GNU General Public License v3.0](LICENSE)
