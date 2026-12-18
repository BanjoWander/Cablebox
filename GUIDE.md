## Upgrade
Finish running recordings and exports. Close the old server. Extract 1.0 RC2 into a new directory. Inside the folder containing Start Cablebox.bat create a data folder and copy data/state.json and optionally data/tmdb.token from the old version. Keep both files private. Keep previous media at its original path. Launch Start Cablebox.bat and refresh with Ctrl+F5. Check archive and export locations before scheduling. Only run one version.

## Find and follow
Select a programme and click Follow show. My shows lists current and future exact title matches across mapped channels, up to 250 results per search. This list lives in this browser. Scheduling is manual. Completed labels check Cablebox history using matching show, episode and subtitle fields, so verify repeats if guide data is incomplete. Search Recordings by show, episode or channel and filter by status. Export history lists the last 30 copies per recording.

## Train a channel logo
Choose Recordings → Trim & export → Channel logo. Move the slider to a scene where the logo is fully visible over a changing background. Choose a corner (bottom right is the Boomerang default). Click Learn logo, then Scan for adverts. Cablebox stores an edge pattern for that channel from about 12 seconds of video. A brief transition should be ignored. If the logo changes, train again or click Forget to restore automatic detection. Detection can mistake other fixed graphics for channel logos. No video or pattern is sent to a recognition service.

Preview shows four stills near the start and end of a proposed break. The outside two show what should remain, the inside two show what would be removed. Click one to seek there. Check both edges. Use Adjust and move In and Out as needed. Undo and Redo last for this edit session until a new scan. Save edits downloads a JSON copy of kept intervals. Load edits checks that it belongs to this recording.

## Export
Library files adds episode NFO, a JSON cut list and a retimed SRT when a selected embedded text track has retained cues. This option applies to encodes only. Match metadata first for better titles. Multiple stories remain in one MKV. Check your media server's naming and metadata preferences before importing. No automatic server upload. Free space refers to the export destination. Target sizes are estimates. One export at a time. Stop export cancels the encode separately from recording. Keep Cablebox running until the status changes.

## Checks
Run python -m unittest discover -s tests and optionally node tests/editor.js from this directory. The local test stream is intentionally shorter than its requested duration.

## Caption safeguards
Open Trim and export. Reset clears previous keep ranges. Scan again after opening the editor. Amber sections disable direct Cut. Use Adjust, review the boundaries, then Cut In–Out to override. Red remains a suggestion. The first readable embedded text track is used with preference for CC1 or English. Matching SRT sidecars are a fallback for analysis only. Without readable captions, dialogue protection is unavailable. The scan uses early music markers and duration clues, not song recognition. Caption gaps and stationary corner edges can be misleading. Verify all boundaries. Scans never restore previously removed ranges automatically.


## Smart cuts and compact MKV exports

1. Open Recordings, then Trim & export on a completed item. Choose Scan for adverts. Keep the editor open while FFmpeg scans locally. A scan writes about 100 MiB per hour to temporary storage and discards it afterwards.
2. Red areas are suggestions only. The scanner pairs black transitions near silence or scene changes at common ad intervals. It also checks for black side bars disappearing for 4 seconds to 10 minutes and returning. Widescreen scenes inside a show can trigger false positives. Logos, dark scenes, short transitions and ads in the same format may hide breaks.
3. Click either time for a still preview. Use Adjust, move the slider, reset In or Out and click Cut In–Out. Cut accepts the suggested times directly. Dismiss keeps the footage. For missed breaks mark In and Out manually and choose Cut In–Out. Green sections remain. Undo restores the previous edit in this session. Reset restores the full timeline. Removing the last kept section also restores the full timeline. Preview frames are approximate. Check opening, second story and credits.
4. Choose H.264 CPU for two-pass size targeting or NVIDIA H.264/H.265 for faster approximate sizing with compatible drivers. Choose Constant quality or enter your own target in Custom MiB. The budget uses kept seconds and allows 160 kb/s for stereo AAC and 1.5% for overhead. Targets are estimates. A large target can make a short or low-bitrate source bigger. Constant quality is the default for clips under three minutes. Rebuild index copies the full recording and ignores all cuts.
5. Choose the text track and Export copy. Only approved cuts affect the output. Check sync, size and picture at joins before adding it to your library. The source remains in place. Use local media you are authorized to edit.


## TMDB and combined episodes
Open Settings and enter your API Read Access Token from https://www.themoviedb.org/settings/api. Test and save. This optional token stays in data/tmdb.token in plain text. Keep it private. Disconnect removes that local file.

Choose Match on TMDB from the guide or recording history. Search the series, select its year and season, then click each story in airing order. Move earlier adjusts the order. Save up to 12 segments per broadcast or save only the series. Choose English or Dutch before selecting stories. Listings can differ from broadcast order. If TMDB already groups two titles in one entry, select that entry once. Metadata is saved per airing locally. Trim and export suggests one combined filename, with a 190-byte base limit. Metadata does not split media, change timers or rewrite existing files.

## Find a show
On now lists current programmes on mapped channels. Search shows (F) checks channel, title, episode, description and category in imported XMLTV listings. Try S8E3 or S08E03. Select an airing to open its details. Results depend on the supplied guide. A filtered guide import replaces existing listings, so include all wanted channel IDs.

## Make an archive and a viewing copy
Use Original stream and MKV when scheduling to preserve the incoming video. Cablebox retains the resulting recording as the archive. For a test use Generate demo clip, then wait for Completed.
1. Open Recordings → Trim & export. Preview frames with the slider. Frame steps use average FPS and are approximate for variable frame rates. The still preview has no audio.
2. Mark In at the first wanted frame and Out at the first unwanted frame. Click + Keep. Repeat around breaks. Green bars indicate kept sections. Remove a section to redo it. Empty list exports the full recording. Cuts are manual and saved in this browser.
3. Pick CPU H.264 or NVIDIA H.264/H.265. NVIDIA needs compatible drivers and FFmpeg. Use CPU if NVENC fails. Choose one supported embedded text track. Exports use the first audio track, AAC 48 kHz, and request keyframes every two seconds. The editor targets SDR video. Only selected text overlapping kept sections is included, with positions cleaned and timestamps adjusted. Check sync at each join. Standalone subtitle files are not imported.
4. Export copy. Leave the app running. One export runs at a time. Copy export path when Ready. Each export has a unique name. The original stays untouched.
5. For seeking issues alone try Rebuild index first. This makes a full MKV copy with original tracks, ignoring cuts and leaving caption styling and keyframe spacing intact. Use an encode to change those. For an older top-left subtitle track, export with the desired text track selected. Future converted broadcast SRT files get cleaned automatically.

## Broadcast captions

Close the previous app and extract this release to a new folder. To migrate, copy your old data folder into this folder. Check the recording path. Previously queued jobs keep their original settings. Reschedule them to enable CC processing.

1. Select an authorized source in Channels. Inspect scans six seconds of video for A53 caption metadata. A negative result can simply mean no dialogue or captions in the sample. This scan does not identify a specific service.
2. Select Original stream, MKV and Broadcast captions. Auto tries CC1 and then digital service 1 with CCExtractor. Choose a specific service for other channels. Broadcast CC works independently of the WebVTT checkbox. NVENC disables broadcast extraction.
3. For precise selection install the CCExtractor command-line program from https://ccextractor.org/ and set the executable path under Settings. Without it Auto and CC1 use FFmpeg's field 1 decoder. This fallback may mix channels in the same field. CCExtractor options follow https://ccextractor.org/public/general/command_line_usage/ . Exact input container support depends on your build.
4. Keep Cablebox open until Finalizing finishes. The recorder saves an adjacent SRT and adds an English-tagged track to MKV when time bounds and order pass. TS gets a sidecar only. English is assumed, not detected. Check the language if you select another service. Allow extra disk space for remuxing. Details reports cue count and warnings. Timing checks cannot establish dialogue sync by ear. Large files can exceed the 15 minute extraction timeout.
5. The samples folder has a silent blue five-second CC1 test clip with the original embedded data and a selectable English subtitle track. In VLC select English to see CABLEBOX TEST around 0.84–3.56 seconds. Move the adjacent SRT away to test only the internal track.

## Add your own authorised channels and programme guide

- **Add source / Channel playlist**: paste the URL of an M3U/M3U8 *channel list* or choose an M3U file. Cablebox reads the display title, TVG ID, TVG name, and group. Exact URLs already present are skipped. A single HLS manifest belongs under **Single channel** instead.
- You can also import an XLSX inventory with a channel name column and a URL/endpoint column. Invalid/redacted endpoints are skipped; a spreadsheet listing is not proof of channel identity or permission. No streams from the inventory are preloaded into the app. Rename incorrect channel labels using **Edit / map**, for example if your authorized Spanish feed is Boing.
- **XMLTV guide**: import an XMLTV `.xml`, `.xml.gz`, or accessible HTTP(S) URL supplied by your TV provider or EPG source. If an M3U channel list advertises an XMLTV URL, Cablebox suggests it for import. Cablebox reads times, titles, episode numbers, descriptions, categories and subtitle declarations. XMLTV timestamps with no timezone are interpreted as UTC; the guide displays your computer's local time. Reimport to refresh schedule data; a previously imported XMLTV URL is remembered locally. Guide imports replace the previous guide.
- Matching uses a playlist's `tvg-id` first, then an exact normalized channel display-name (only when unique). **Channels / Edit / map** lets you rename the channel and choose the correct guide ID. The app does not infer a channel's identity from the video picture. Inspect shows exposed stream metadata, not visual identity confirmation.
- **Inspect** probes an authorized source for video dimensions, codec, frame-rate ratio, scan-order metadata, audio tracks and subtitles. This is optional; when inspected, the recorded video is the highest-resolution exposed video stream found by the probe. Otherwise the recorder uses the first exposed video stream. If the provider changes its feed, inspect it again. Format/bitrate and source detail are not the same thing.

## Record

Select a programme in the guide, choose the output format, and schedule it. Upcoming programmes start at their broadcast time, including configured pre/post padding. On-air programmes start now; previous minutes are not recoverable. Past programmes cannot be downloaded by this MVP. It does not implement catch-up APIs or copy protection bypasses.

The default **Original stream (no re-encode)** remuxes the actual stream using FFmpeg, preserving compatible video/audio/subtitle tracks. Optional **H.264 NVIDIA NVENC** encodes video during capture (requires a compatible GPU, FFmpeg build and driver; not hardware-tested). Original copy is the recommended preservation mode. MPEG-TS can suit broadcast subtitle codecs; MKV can suit compatible text subtitle tracks. If a subtitle codec is unsupported by the selected container, recording may fail; retry with a compatible container or disable subtitle preservation. XMLTV subtitle declarations do not guarantee subtitles are actually present. Subtitle creation, OCR extraction of burned-in text, and downloaded subtitle search are not implemented. A completed file is probed to report the actual subtitle tracks and languages.

The **Recordings** tab shows scheduling, active capture, the file size, and the final subtitle count. You can stop, cancel or download the local result. Partial recordings are retained. The app does not automatically retry unstable streams; a failed/partial job is explicitly labeled. Raw FFmpeg diagnostics are stored in the private data directory (they may contain source credentials). Set the output folder in Settings, including a NAS mapped drive or UNC path accessible to your account.

## Privacy and limitations

- Listens on loopback only. Sources and optional TMDB lookups contact external services. A local session token protects write requests. Do not expose the port to your network or internet.
- Channel URLs and recording configuration are stored in `data/state.json`; keep the folder private if URLs contain credentials. Logs may contain stream details. The app's output defaults to `data/recordings`.
- Guide imports are capped at 45 MB compressed / 512 MiB decompressed and the 3 days before to 21 days after today. Very large channel lists are capped to the first 5,000 channels. No automatic third-party EPG scraping, channel video recognition, DRM circumvention, or automatic commercial removal. A stream URL must be HTTP(S).
- Scheduler runs only while the host computer and application are online. Missed windows are not recovered. If a source disconnects, a partial output may still be useful, but it is not guaranteed playable.
- This release candidate was tested on a local Linux runner with Python/FFmpeg and a synthetic fixture. Windows launcher and GPU encoding require local testing on your PC.

- Browser layout, Windows launcher, live provider compatibility and GPU encoding need testing on your device. Treat advert suggestions as editable guesses.
