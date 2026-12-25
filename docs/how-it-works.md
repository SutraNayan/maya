# How Maya works

## One call, step by step

1. **The call comes in.** Twilio asks Maya's server what to do. The server checks that the request really came from Twilio and saves the caller's number right away.
2. **Maya greets the caller** and says she's an AI assistant.
3. **They talk.** Pipecat reduces background noise and works out when the caller has finished speaking. Gemini Live listens and replies out loud.
4. **Details are saved during the call.** When a caller gives a name, an area or a budget, code saves it at once. A dropped call can still leave a usable lead.
5. **Maya's words are checked.** Code can cut off a banned phrase while she's speaking. A second AI model checks her finished replies.
6. **The call ends.** A summary goes to the agent on Telegram, with buttons to text or call back.

## Why the AI doesn't make the decisions

My first version, in January 2026, put its promises in the AI's instructions. The instructions said it would text me every lead, but no code ever sent a text. It looked finished, and it wasn't.

So in the version I started in November, the important jobs belong to code:

| Job | Who does it |
| --- | --- |
| Listening and speaking | The AI |
| Saving the lead | Code |
| Ending the call | Code, when the AI or the caller asks |
| Checking for banned phrases | Code, plus a second AI model |
| Sending the alert | Code |

## If something goes wrong

| Problem | What happens |
| --- | --- |
| The call drops | What was saved so far still becomes an alert |
| The database is down | The server writes the details to a file and adds them later |
| The voice AI stops answering | After 4 seconds, the code opens a new session and asks again |
| A new release has a problem | The previous version is kept ready, so I can switch back |

## Privacy

- Call audio is never stored. Transcripts and lead details are saved so the agent can follow up.
- The dashboard needs a sign-in, and has a demo mode that hides real callers.

## Not built yet

- Automatic deletion. Transcripts and leads should be deleted after 90 days, but that part isn't built.
- Live home listings
- Answers from my own documents or the web
- Sign-up for other agents. Maya's settings are separate from her code, so setting her up for someone else shouldn't mean changing code, but I haven't done it yet.
