# AI auto clipper for Twitch streams (Claude skill)

An open source AI clipper that runs on your own computer. Give Claude a stream recording. It picks the best moment and cuts a vertical clip for TikTok, YouTube Shorts and Reels, with the face cam on top, captions and a title. Free, MIT, no watermark. Works with GTA, Just Chatting or any other recording.

![A stream recording on the left, the finished vertical clip on the right](demo.gif)

```
> Clip my-stream.mp4 for TikTok.
```

The clip above is a real result of this one sentence. Claude Code needed 67 seconds for a one-minute recording. The stream is our own cartoon.

## Install

**Claude Code, with the Twitch connector included**

```
/plugin marketplace add clipsie-app/claude-clipping-skill
/plugin install clip-twitch-streams@clipsie
```

**Claude Code, Codex, Cursor and other agents**

```
npx skills add clipsie-app/claude-clipping-skill
```

You need [ffmpeg](https://ffmpeg.org/download.html) and Python 3.9 or newer. For captions, also run `pip install faster-whisper`.

## What you can ask

- `Clip my-stream.mp4 for TikTok.`
- `What are the best moments of twitch.tv/videos/123456789?`
- `Turn clip.mp4 vertical, face cam on top.`
- `Find the three funniest moments in the first hour and show me before you cut.`

## How it finds the moments

- **Streams on Twitch:** the [Clipsie connector](https://clipsie.app/tools/clip-twitch-with-claude) shows Claude what viewers clipped, at which second, and how many views those clips have. No login, no key.
- **Recordings:** Claude writes down what was said, looks through pictures of the stream and picks a moment with a start and an end.

## What it doesn't do

- It doesn't download videos. Use your OBS recording, or download your stream from your Twitch Video Producer.
- It doesn't post. Watch the clip first; Claude picks the moment, and it can be wrong.

## The cutting script without Claude

`skills/clip-twitch-streams/scripts/vertical.py` is one Python file and works alone:

```
python3 vertical.py words stream.mp4 1200 1240 words.json
python3 vertical.py cut stream.mp4 1200 1240 clip.mp4 --cam 1328,48,544,332 --words words.json --hook "Win this, get pancakes"
```

`--cam` is the face cam in the source as x, y, width, height. Without a face cam, use `--layout fill` or `--layout whole`.

## Made by Clipsie

[Clipsie](https://clipsie.app/s/ghs) does this by itself after every Twitch stream: it finds the moments, cuts them, adds captions and posts to YouTube and TikTok. The first clip is free, no card.

Problems or ideas: open an issue. Not affiliated with Twitch or Anthropic.
