![Cablebox](cablebox-logo.svg)

# Set up Cablebox on Windows

Start with a ten-second local recording. You can check the picture, sound, subtitles and editor before adding any channels.

Already running Cablebox? [Follow the upgrade instructions](GUIDE.md#upgrade) to keep your schedules and recordings.

## 1. Extract the app

Download [Cablebox 1.0 RC2](https://github.com/BanjoWander/Cablebox/releases/download/v1.0.0-rc.2/Cablebox-1.0-RC2.zip). Right-click the ZIP in File Explorer and choose **Extract All**. Open the extracted folder containing **Start Cablebox.bat**. Keep the subfolders together.

## 2. Install the two requirements

- Install [Python 3.10 or newer](https://www.python.org/downloads/windows/). In a new Command Prompt, try `py -3 --version` or `python --version`.
- Open [FFmpeg downloads](https://ffmpeg.org/download.html), choose Windows and follow a Windows build link. Get a compiled build with libx264. Extract it and copy **ffmpeg.exe** and **ffprobe.exe** from its **bin** folder into Cablebox’s **tools** folder. Skip this copy if both commands are already on your PATH.

Your folder should look like this, among other files.

```text
Cablebox-1.0-RC2/
    Start Cablebox.bat
    cablebox.py
    tools/
        ffmpeg.exe
        ffprobe.exe
    web/
        index.html
```

You can skip CCExtractor, NVIDIA drivers and TMDB credentials for the demo.

## 3. Start the recorder

Double-click **Start Cablebox.bat**. Leave the console open. If the browser does not open, visit [the local dashboard](http://127.0.0.1:8765) on the same PC.

Open **Settings**. Under **Recording storage**, choose an **Archive folder** for full captures and a **Clean export folder** for edited copies. For an SSD, select folders on that drive. Click **Save settings**.

Open **Setup & help → Check folder**. Confirm that the archive folder is writable and has enough free space. If the tools are missing, enter both executable paths in **Settings → Media tools**, save and check again.

## 4. Make a test recording

Select **Setup & help → Demo clip**. After about ten seconds, look in **Recordings** for **Synthetic colour bars** with status **Completed**. Play the saved file at low volume. You should see a test pattern and hear a steady tone. Select the subtitle track in your player to check the text.

## 5. Try a safe edit

Open **Trim & export** on the demo. Move the slider to about two seconds, click **In**, then move to eight seconds and click **Out**. Click **+ Keep**. Check the kept duration is about six seconds.

Choose **H.264 CPU** and **Constant quality**. Enter a filename and click **Export copy**. Play the shorter copy and confirm the archive is still ten seconds long. An empty keep list exports the whole recording. Remux ignores cuts.

## 6. Connect your own channels

Use only trusted sources you have permission to access and record. No channels come with Cablebox.

| What you have | Where to put it |
| --- | --- |
| An M3U list of channels | **Add source → Channel playlist** |
| One live stream, including a single HLS manifest | **Add source → Single channel** |
| Programme listings in XMLTV or XMLTV.gz | **Add source → XMLTV guide** |

Import channels first. For a large guide, select **Use my channel IDs** before importing. If a channel stays unmatched, open **Channels → Edit / map** and pick the correct feed. Check the time of a known show. Each guide import replaces the previous listings.

## 7. Schedule a programme

Select a future programme in **TV guide**. For a first test, choose **Original stream**, **Matroska (.mkv)** and **Auto · CC1 first** if you want broadcast captions. Captions depend on the source. Click **Schedule recording** and confirm the time in **Recordings**. Without a guide, use **Record** on a channel to start a timed capture.

Keep the PC awake, the drive connected and the console running until the recording finishes. [Read the full guide](GUIDE.md) for caption extraction, logo training, reviewing breaks and combining episodes.

## If something goes wrong

| Symptom | First check |
| --- | --- |
| The launcher closes or shows an error | Open Command Prompt in the extracted folder and run `py -3 cablebox.py` to read the error. |
| Demo clip is disabled | Check that both executable paths point to actual files. Restart after changing PATH. |
| Demo works but a channel fails | Use **Inspect** on the channel and check your provider’s availability. |
| Export is too large | Choose **Custom MiB** and enter a target. CPU two-pass encoding aims for that size. |
| Settings cannot load | Close the server and back up your data folder before restoring a valid state file. |

For a [bug report](https://github.com/BanjoWander/Cablebox/issues), include your OS, Cablebox version and the step that failed. Remove private URLs, credentials and local paths. Never attach your data folder or raw logs.
