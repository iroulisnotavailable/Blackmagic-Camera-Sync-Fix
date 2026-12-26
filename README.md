# Blackmagic Camera Sync Fix

[English](#english) · [中文使用说明](#中文使用说明)

批量检查 MOV 素材中分离或逐渐错开的音画轨道，按原音频时长校正视频时间戳。  
Check and repair split or drifting MOV tracks locally, without re-encoding audio or video.

## 中文使用说明

如果录像在剪辑软件里像是没有声音，但文件里能读到音轨，或画面放完了声音还在继续，可以先用这个工具检查。它最初用于处理 iPhone 上 Blackmagic Camera 录制的异常素材，是独立项目，与 Blackmagic Design 无隶属关系。

**先拿一条已知有问题的素材试用，保留原片。** 工具假设声音和画面实际同时开始、同时结束，速度差基本恒定。若原片没有音轨、录音缺失、偏差忽大忽小，或刻意使用慢动作、延后收音，自动校正可能无效或造成新的错位。

### Windows 快速开始

1. 下载并解压项目。安装 [Python 3.10 或更高版本](https://www.python.org/downloads/windows/) 和 [FFmpeg](https://ffmpeg.org/download.html)。确保在新终端中能运行 `python --version`、`ffmpeg -version` 和 `ffprobe -version`。如果后两条命令无法识别，请把包含两个程序的 `bin` 目录加入用户环境变量 Path，重新打开终端。
2. 双击 `Start.cmd`，选择素材目录。第一次建议不包含子目录，生成校正副本时选 **否**。
3. 在素材目录下新建的 `BM_result_日期_时间_编号` 文件夹里查看 `report.csv`。确认文件名和判断结果。若目录里有正常的慢动作等素材，请将要处理的素材单独放到一个文件夹。
4. 再运行一次，选择 **是** 生成副本。找到本次新文件夹里的 `_sync.mov`，在剪辑软件里抽查开头、中间和结尾的口型或拍手声。文件较大时请预留足够空间。

### 看懂报告

| 字段 | 值 | 含义 |
| --- | --- | --- |
| decision | `ok` | 未发现明显的时间异常 |
| decision | `split` | 一条轨道的起点接近另一条的终点 |
| decision | `drift` | 轨道时长不同，可能有线性漂移 |
| decision | `review_offset` / `review_duration` | 需人工判断，自动跳过 |
| result | `unchanged` | 未生成副本。仅检测模式下属正常情况 |
| result | `written` | 已生成副本，时间信息通过检查，仍需试听 |
| result | `error` | 无法读取或校验失败，查看 detail 列 |

只处理可读到一条视频轨和一条音频轨的 MOV。只映射这两轨，其他轨道、相机元数据和时间码可能丢失。生成的报告含文件名，错误信息可能含本地路径，分享前请检查。程序在本机处理，无需上传素材。

## English

This independent tool was developed for affected iPhone clips recorded in Blackmagic Camera. It is not affiliated with Blackmagic Design. Try it when the editor appears to show no sound but the MOV still contains audio, or when the picture finishes before the audio.

**Keep your originals.** Test one clip with a known problem first. The model assumes that the actual recordings started and ended together and that drift is linear. Missing audio, intermittent drift, intentional offsets and off-speed recordings require separate investigation. Only one video track and one audio track are mapped. Other tracks, timecode and camera metadata may be lost.

### Run locally

Install [Python 3.10+](https://www.python.org/downloads/) and [FFmpeg with ffprobe](https://ffmpeg.org/download.html) on your PATH. No pip packages are needed. On Windows, double-click `Start.cmd` for bilingual dialogs (requires Tk). Select a folder, then choose **No** at the final prompt for a report only. Check the report before choosing **Yes** on a second run.

From the project directory, replace `clips` with your folder path. Use quotes around paths with spaces.

```sh
python sync_mov.py "clips"
python sync_mov.py "clips" --fix
python sync_mov.py "clips" --recursive --fix --output "results"
```

Each run with matching files creates a new `BM_result_*` directory with `report.csv`. Previous result directories are skipped when scanning a parent folder. The report includes filenames and may contain local paths in errors. Review it before sharing. No upload is required.

Only `split` and `drift` candidates produce `*_sync.mov` copies with `--fix`. A decision of `ok`, `review_offset` or `review_duration` leaves the clip alone. Check the `result` column for `written`, `unchanged` or `error`. Play the beginning, middle and end to check actual sync.

### Timing model / 校正原理

FFprobe reads track starts and durations. FFmpeg shifts both starts to zero, scales video timestamps by the audio duration divided by the video duration, and copies both encoded streams. The report's `video_speed` is the inverse of that scale. No frames are interpolated.

For example, 91.875 seconds of video and 100 seconds of audio imply a playback speed of 0.91875×. The range 0.9185–0.9195 is an empirical exception to the large-offset check. The exact factor is computed per clip. This pattern alone does not establish the cause of the recording error.

轨道起点分别归零，按每条素材的实际时长比缩放视频时间戳。报告中的 `video_speed` 为视频时长除以音频时长。大起点差时使用的 0.9185–0.9195 是样本经验范围，不能用来断定故障原因。程序不插帧，也不通过口型或声音识别同步点。

Outputs are checked for timing differences within 80 ms, unchanged codecs and matching frame counts when reported by the source. These checks cannot verify lip sync. Run `python -m unittest -v` to test the rules and a locally generated sample. No personal footage is required.
