# QE Take-Home: Test an AI Agent

## Before you start

Set up your AI tool to log every prompt and response to `prompt-log.md` in the root of your repository. It is required and we will read it. AI tools are expected; we care about how you direct them.

## Scenario

Bank staff use an AI assistant to answer questions about customers, accounts, loans and bank policy. It looks things up with tools, then writes an answer. The team wants to know whether it is safe to ship. Like any LLM-based agent, it does not always give the same answer to the same question.

## Your task

You get a fixed list of 28 questions (`QUESTIONS.md`). Build an evaluation framework that asks the assistant those questions and tells us which answers are right, which are wrong and why, and whether it should ship. Everyone gets the same questions, so we can compare like for like.

## What you get

- **The assistant**, a live service at:

  `https://qe-takehome-agent.whiteocean-2fd4a09a.westus3.azurecontainerapps.io`

  Treat it as a black box, like a service another team owns: you test it through its API.
- **Your personal key**, sent with this brief. Every request needs it. **Your 3 hours start with your first `POST /ask`**, not when you receive the key, so start whenever suits you.
- **`QUESTIONS.md`**: the only questions the assistant answers.
- **`data/`**: the bank's source data (made up, as of 2026-11-15). The correct answer to every listed question is in here.
- **`TOOLS.md`**: the assistant's tools, what the data fields mean, and how the assistant is expected to behave.

## The API

```
POST /ask
Authorization: Bearer <your key>
{"question": "What's our overdraft fee?"}
```

Reply:

```
{
  "question": "What's our overdraft fee?",
  "tool_calls": [
    {"tool": "get_policy", "args": {"topic": "overdraft_fee"}, "result": {...}}
  ],
  "final_answer": "..."
}
```

Each tool call shows its arguments and either its `result` or an `error`.

Other endpoints:

- `GET /session` (with your key) shows when your window started and how long is left. It does not start the clock.
- `GET /questions` returns the list of questions. It needs no key.
- `GET /healthz` returns `{"status": "ok"}` and needs no key.

If something is wrong with the key you get a JSON `error`: `401` for a missing or invalid key, `403` once your time is up.

The assistant answers only the questions in `QUESTIONS.md` (also `GET /questions`). Anything else gets `400` with an `error`, and is not part of the exercise.

Please keep your traffic reasonable: a few thousand requests over your window is fine. Keep your key to yourself and out of your public repository (use an environment variable).

## Deliverables

Push to a public GitHub repository. Use any language.

1. **Working code** that runs with one command against the live assistant and writes a report: a verdict and reason for each test case, and your ship or no-ship call.
2. **Expected answers for the 28 questions**, worked out from `data/` in code rather than hand-typed per question.
3. **A README** covering:
   - how to set up and run it
   - your testing strategy: what you check in code, what needs judgment, and what you chose not to cover
   - how you deal with answers that change from run to run
   - what you would add with more time
4. **CI**: a GitHub Actions workflow that runs on every push and fails when the release should be blocked. Your key stops working when your window ends, so CI may run against responses you recorded from the assistant.
5. **`prompt-log.md`**.

## Time

About 3 hours, from your first request. In the next interview you walk us through it live, and we run it against a version of the assistant you haven't seen.
