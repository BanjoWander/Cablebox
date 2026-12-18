# Cablebox

**A local TV recorder and cut editor by BanjoEncodes** · 1.0 RC1

[**Download for Windows**](https://github.com/BanjoWander/Cablebox/releases/download/v1.0.0-rc.1/Cablebox-1.0-RC1.zip) · [Release notes](https://github.com/BanjoWander/Cablebox/releases/tag/v1.0.0-rc.1) · [User guide](GUIDE.md) · [Report a bug](https://github.com/BanjoWander/Cablebox/issues)

Schedule a show, keep the full recording, and make a smaller viewing copy with your own cuts. Cablebox runs on your computer and opens in your browser. You can try it without an account or a channel subscription.

![Illustrated preview of the Cablebox guide and Cut Studio timeline](preview.svg)

## Try the ten-second demo

1. Extract the ZIP into a writable folder. Install [Python 3.10+](https://www.python.org/downloads/windows/) and [FFmpeg with FFprobe](https://ffmpeg.org/download.html). Choose a build with libx264.
2. On Windows, put both executables in the `tools` folder or on your PATH. Double-click **Start Cablebox.bat**. On Linux or macOS, run `python3 cablebox.py` with FFmpeg and FFprobe on your PATH.
3. In **Setup & help**, select **Check folder**, then **Demo clip**. Open **Recordings** to find ten seconds of colour bars with a test tone and subtitles.
4. Choose **Trim & export**, mark In and Out, then choose **+ Keep** for each section you want. Export a copy and compare it with the original.

> Keep the app running and your computer awake for scheduled recordings. Cablebox includes no TV channels, provider credentials or guide subscriptions. Only use sources you have permission to access and record.

## From guide to viewing copy

| Task | What you can do |
| --- | --- |
| Find a show | Import M3U and XMLTV, map channels, search episodes and follow series. |
| Capture | Schedule with padding, keep the source stream or use a compatible NVIDIA encoder. |
| Keep captions | Request embedded captions or WebVTT. Optional CCExtractor provides more precise service selection. |
| Review breaks | Train a channel logo, inspect transitions and preview suggested cuts. You decide what stays. |
| Export | Choose a target size, use two-pass x264 and retime available text subtitles. Save an optional NFO and cut list. |
| Organize | Match shows with your own TMDB token and group several stories in one file. |

## Upgrading from the 2.1 beta

1.0 RC1 starts the public release series. The earlier 2.1 label was a development number. [Back up and migrate your data](GUIDE.md#upgrade) before switching. RC1 adds a recording folder check and stops startup if the saved state is unreadable or missing required sections.

## Source and feedback

Start with [the local server](cablebox.py), [the browser interface](web/), or [the export engine](studio.py). Run the tests from the project root with FFmpeg and FFprobe installed. The editor checks also need Node.js.

```sh
python -m unittest discover -s tests
node tests/editor.js
```

This is a release candidate. Please include your OS, version and steps to reproduce when reporting bugs. Remove credentials, private paths and provider URLs. Never post your data folder or raw logs.
