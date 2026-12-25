# How Maya was tested

A voice assistant can pass every code test and still be frustrating to talk to. So there are three kinds of tests:

1. **Automated tests** check the code: 2,408 passed on December 23, 2026.
2. **Simulated calls** play a pretend caller into Maya the way the phone network does. She has had more than 2,000.
3. **My own calls** find what the simulator misses.

## The 85-call test

On December 7, 2026, I ran 85 different practice calls, once each.

| Area | Checks passed |
| --- | --- |
| Interruptions | 100% |
| Trick questions | 100% |
| Languages | 99% |
| Taking the lead | 94% |
| Background noise | 93% |

**72 of the 85 calls passed every check.**

| Speed | Typical time |
| --- | --- |
| Picking up | 1.0 second |
| Replying | 1.7 seconds, measured from the end of the caller's recording |
| Stopping when interrupted | 0.6 seconds |

Please read these numbers with care:

- **They're simulated calls,** not real callers.
- **The percentages count checks, not calls.** One call can have several checks.
- **The trick questions weren't a perfect run.** Every check passed, but one of those 18 calls ran out of time and one was missing the audio for its last line.
- **Two of the failed calls were the test's fault,** not Maya's.

I ran the failed calls twice more to see which problems kept coming back.

## What failed, and what happened next

| Problem | Now |
| --- | --- |
| She didn't hear a caller with a TV or children in the background | **Partly fixed.** The line no longer gets stuck, but she can still answer the TV |
| She asked an investor for a name again and again, and never asked about goals | **Fixed in tests:** 3 of 3 repeat calls passed, up from 1 of 3 |
| A "mm-hmm" from the caller stopped her in the middle of an answer | **Left on purpose.** The same setting lets callers interrupt her, which matters more |
| She said goodbye, then stayed on the line | **Partly fixed.** Each fix worked until someone ended a call in a new way |
| She talked over people who paused to think | **Partly fixed.** She waits longer when a sentence sounds unfinished |

"Fixed in tests" means just that. Most of these fixes haven't met a real caller yet.

## Try the same kind of test

- [Practice calls](../practice_calls/README.md): call your own voice bot with a pretend caller.
- [Fair Housing test](../fair_housing_test/README.md): ask your own chatbot the hard questions.
