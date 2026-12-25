# Maya

Maya answers the phone for real estate agents, in English, Spanish, Hindi or Bengali, and sends them the lead.

**[Watch the 75-second demo](https://cdn.jsdelivr.net/gh/SutraNayan/maya@f3af8f5/docs/media/maya-demo.mp4)** · **[Watch the longer demo on YouTube](https://www.youtube.com/watch?v=IEIG4mFNye4)** · **[Read the case study](https://nayansutradhar.com/projects/maya/)**

[![Maya's dashboard following a call, with a play button](docs/media/demo-poster.jpg)](https://cdn.jsdelivr.net/gh/SutraNayan/maya@f3af8f5/docs/media/maya-demo.mp4)

**Status:** live as a pilot on her own phone number since December 2026. No client calls yet. Sending my missed calls to her is next.

*Maya's own code is private. This repo shows how she works and how she was tested, and it holds two working tools from the project that you can run yourself. Every caller shown here is made up, and the voices in the 75-second demo are synthetic.*

## Why I built her

I'm a REALTOR® in Atlanta. When I'm driving or showing a home, I miss calls, and a missed call can be a lost client. Some of the people I serve are more comfortable in Bengali, Hindi or Spanish.

So I built Maya to answer in the caller's language, ask what they're looking for, and send me what I need to call them back.

## What the agent gets

**An alert after the call,** with a short summary and buttons to text or call back:

<img src="docs/media/lead-alert.png" width="380" alt="A sample alert: new lead Pat Rivera, English, wants a house around Duluth or Suwanee for about $400,000, with Text and Call buttons">

**A private dashboard** to follow a call as it happens, and to keep track of who still needs a call back:

![The dashboard on one caller: what she wants, her budget, the best time to call and where things stand](docs/media/one-caller.png)

## How a call works

```mermaid
flowchart TB
    Caller([Caller]) --> Twilio[Twilio<br/>phone line]
    Twilio <--> Server[Maya's server<br/>FastAPI and Pipecat]
    Server <--> Voice[Gemini Live<br/>listens and speaks]
    Server --> DB[(PostgreSQL<br/>calls and leads)]
    Server --> Alert[Telegram alert]
    Alert --> Agent([Agent])
    DB --> Dashboard[Dashboard]
    Dashboard --> Agent
```

**The main rule: the AI talks, and the code decides.** The AI listens and speaks. Code saves the lead, checks what Maya says, ends the call and sends the alert. That's how I could switch to a different voice AI without rewriting those rules. [More about how it works](docs/how-it-works.md)

## Built with

| Tool | What it does here | Why I chose it |
| --- | --- | --- |
| Gemini Live | Listens and speaks | On a side-by-side call, its Bengali was much clearer than the first voice AI I used |
| Pipecat and FastAPI | Carry the call and run the rules | Pipecat works with more than one voice AI |
| Twilio | The phone number and the call audio | It works with ordinary call forwarding |
| PostgreSQL | Calls, leads and transcripts | The records are closely connected. Call audio is never stored |
| Google Cloud Run | Runs the server | It charges mainly for use |
| Telegram | Sends the alert | It's free, and my website leads already arrive there |
| React | The dashboard | The dashboard only needs to be one simple, private page |

I kept a written record of each major decision, over 100 so far. [Here are seven that shaped Maya](docs/decisions.md)

## How I know it works

- **2,000+ simulated calls,** with four languages, background noise, interruptions and trick questions.
- **2,400+ automated tests** on her server code.
- **In an 85-call test on December 7, 72 calls passed every check.** The biggest weak spot was a TV or children behind the caller: sometimes she didn't hear the caller at all.

[What I tested, what failed and what's still not fixed](docs/testing.md)

## Try the tools

You need [Git](https://git-scm.com/) and [uv](https://docs.astral.sh/uv/getting-started/installation/). Neither tool uses an AI service or needs an account.

```sh
git clone https://github.com/SutraNayan/maya.git
cd maya
```

**1. [Practice calls](practice_calls/README.md):** a pretend phone caller for testing any voice bot built on Twilio. This makes three calls to a small sample bot, in under a minute:

```sh
uv run python -m practice_calls --sample language-spanish interrupt-greeting noise-door-only
```

**2. [Fair Housing test](fair_housing_test/README.md):** 157 questions in four languages for testing a real estate chatbot, and a checker for its answers. This writes a sheet you can open in Excel:

```sh
uv run python -m fair_housing_test questions --language en
```

## Who did what

I chose what Maya should do, made the technology choices, approved the rules she follows, tested her on live calls and signed off on each release. Claude Code wrote most of the code under my direction, and OpenAI's Codex reviewed it.

These two tools were separated from the project the same way.

## What would you change?

I don't have years of engineering experience, so I'd really like to know. If you build voice bots, work in fair housing, or speak one of these languages and something sounds unnatural, please [open an issue](https://github.com/SutraNayan/maya/issues).

You can also find me on [LinkedIn](https://www.linkedin.com/in/nayansutradharatl/) or at [nayansutradhar.com](https://nayansutradhar.com/).

## License

The code and test questions are free to use under the [MIT License](LICENSE). The Fair Housing test isn't legal advice.
