# Practice calls

A pretend phone caller for testing a voice bot. It connects to your bot the way Twilio Media Streams does, so you can find problems without picking up a phone.

There are 24 calls: four languages, background noise, interruptions, a wrong number, and callers who are quiet or unsure.

## Try it first

This calls a small sample bot on your own computer. No account is needed.

```sh
uv run python -m practice_calls --sample language-spanish interrupt-greeting noise-door-only
```

You'll see a table like this:

| Call | Picked up | Replied | Stopped | Check | Note |
|---|---|---|---|---|---|
| language-spanish | 0.0 s | 0.7 s | – | – | nothing to check; listen to the recording |
| interrupt-greeting | 0.0 s | 0.7 s | 0.1 s | pass |  |
| noise-door-only | 0.0 s | – | – | pass |  |

The sample bot only plays tones and understands nothing. Try it on `noise-kids` or `noise-speakerphone-echo` to see what failing looks like.

## Call your own bot

> Your bot may use paid services, such as an AI voice. Start with one call.

**If you know its Media Streams address:**

```sh
uv run python -m practice_calls --stream wss://your-bot.example/stream language-english
```

**If you know its Twilio voice webhook,** the tool signs its request the way Twilio does. Put your auth token in the environment, never in the command:

```sh
read -rs TWILIO_AUTH_TOKEN && export TWILIO_AUTH_TOKEN
uv run python -m practice_calls --webhook https://your-bot.example/incoming-call language-english
```

Paste the token after the first line and press Enter. It won't show on the screen.

**Useful extras:**

- `--list` shows every call.
- `--recordings recordings` saves each call as a sound file, with the caller on the left and the bot on the right.
- With no names, it makes all 24 calls, one at a time. Allow about 15 minutes.

## What it can and can't tell you

It measures time, and checks things you can hear: did the bot answer, did it stop when interrupted, did it ignore a cough. It can't tell whether the answer was *right*. Listen to the recordings for that.

## Add your own call

Copy a file in [`calls`](calls) and put the caller's voice in `calls/audio/<id>/turn-0.ulaw`. The sound must be 8 kHz μ-law, and [FFmpeg](https://ffmpeg.org/) can make it:

```sh
ffmpeg -i hello.wav -ar 8000 -ac 1 -f mulaw turn-0.ulaw
```

The included voices were made with Google Cloud Text-to-Speech. None is a real caller.
