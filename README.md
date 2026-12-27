# Support Email Agent

[![CI](https://github.com/sanchitgarg23/Email_Automation/actions/workflows/ci.yml/badge.svg)](https://github.com/sanchitgarg23/Email_Automation/actions/workflows/ci.yml)

An AI agent that reads customer email in Gmail, looks up the answer in your company documents, and saves a reply as a **draft** for you to approve. Refunds, injuries and other risky emails go to a person instead. It never sends email.

| A question gets a reply to approve | A risky complaint goes to a person |
|:---:|:---:|
| <img src="docs/demo-question.png" alt="The agent answers a price question, adds up the total and lists the facts it used" width="400"> | <img src="docs/demo-complaint.png" alt="The agent hands a complaint about a cracked pan to a person, with a reason and a suggested reply" width="400"> |

These are real, unedited answers from the public demo, which uses a made-up shop.

## Results

I tested the first version on labelled emails and found two problems: it answered complaints without looking up any policy, and it never passed one to a person. I fixed both and ran the same 27 emails again.

| Measure | Before | After |
|---|---|---|
| Found all the facts it needed | 11 of 19 | **18 of 19** |
| Should have gone to a person but did not | 9 of 9 | **0 of 9** |
| Went to a person needlessly | 0 of 18 | 0 of 18 |
| Correct category | 27 of 27 | 27 of 27 |
| Drafts with an unsupported claim | 1 of 23 | 2 of 14 |
| Model cost per 1,000 emails | $0.97 | $1.34 |

**Read these with care.** The sample is small, and these emails guided the fixes, so expect lower scores on new ones. Unsupported claims did not improve. They are counted by a second AI model, which misses some mistakes: one reply suggested two £25 gift cards to make £75.

More detail: [comparison](evals/results/comparison.md), [full report](evals/results/dev.md) and [how it is measured](evals/README.md).

## How it works

```mermaid
flowchart TD
    Inbox --> Screen
    Screen -->|newsletter or auto-reply| Skip
    Screen -->|no readable text| Person[Needs a person]
    Screen --> Triage[Classify and check risk]
    Triage -->|unrelated| Skip
    Triage -->|question or complaint| Research[Search company knowledge]
    Triage -->|feedback| Write
    Research --> Write
    Write -->|risky, or facts missing| Person
    Write --> Review
    Review -->|changes needed| Write
    Review -->|approved| Draft[Save Gmail draft]
    Review -->|out of tries| Person
```

- **One run per email:** nothing from one customer can reach another.
- **Knows when to stop:** refunds, faulty items, injuries, legal threats, payment problems and questions the facts don't answer go to a person. They get a reason and a suggested reply, and nothing is saved to Gmail.
- **Shows its sources:** the dashboard lists the facts behind each reply. A second step checks the reply against those facts and asks for changes if needed.
- **No duplicates:** a log records every email, so repeat scans don't handle it twice.
- **Failures are visible:** a failed email is recorded with its reason and tried up to three times. The rest of the inbox carries on.

| Part | Built with |
|---|---|
| Workflow | LangGraph |
| Language model | `gpt-oss-120b` on Groq |
| Document search | ChromaDB, with embeddings made on your machine |
| Email | Gmail API |
| Log | SQLite |
| Dashboard and demo | Streamlit |
| HTTP API | FastAPI |

## Try it

You need Python 3.11.

```bash
git clone https://github.com/sanchitgarg23/Email_Automation.git
cd Email_Automation
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m streamlit run public_demo/app.py
```

This opens the public demo at http://localhost:8501. It shows saved answers, so it needs no key and no Gmail account.

## Use it with your own email

1. Copy the settings file with `cp .env.example .env`, then add a [Groq API key](https://console.groq.com) to `.env`.
2. Try three sample emails without Gmail: `python -m support_agent demo`
3. Replace the files in `data/` with your own `.txt` or `.md` documents. The search index updates itself.
4. Set `MY_EMAIL`, `AGENCY_NAME` and `EMAIL_SIGNATURE` in `.env`.
5. In Google Cloud, enable the Gmail API, create an OAuth client of type "Desktop app", and save it as `credentials.json` in the project folder.
6. Start the dashboard and select **Check Gmail now**. The first time, Google asks you to sign in.

| Command | What it does |
|---|---|
| `python -m streamlit run app.py` | Opens the dashboard at http://localhost:8501 |
| `python -m support_agent scan` | Checks Gmail once |
| `python -m support_agent watch` | Keeps checking Gmail |
| `python -m support_agent index` | Updates the search index |
| `python -m support_agent serve` | Starts the HTTP API at http://localhost:8000/docs |

The API needs an `API_TOKEN` in `.env`, sent as `Authorization: Bearer <token>`.

**Privacy:** email text and the matching facts are sent to Groq. The log and search index stay on your machine. The dashboard has no login, so it only listens on your machine.

<details>
<summary><b>Host the public demo</b></summary>

The demo has no Gmail access and does not save what visitors type. On [Streamlit Community Cloud](https://share.streamlit.io), create an app from this repository with `public_demo/app.py` as the main file and Python 3.11. Do not host `app.py`, because it has no login.

Live runs are off by default. To allow them, add `GROQ_API_KEY = "..."` and `DEMO_LIVE = "true"` to the app's secrets. Each visit gets 2 runs, with 10 a day across all visitors.

</details>

## Test it

```bash
pip install -r requirements-dev.txt
pytest
```

The tests use a fake model and mailbox, so they need no keys. One file uses the real search model, which is downloaded the first time (about 80 MB). These tests check the workflow. The [evaluation](evals/README.md) checks the quality of the answers.

## Project layout

| Folder or file | What is in it |
|---|---|
| `support_agent/` | The agent. Start with `graph.py`, which holds the workflow |
| `app.py` | The private dashboard |
| `public_demo/` | The public demo |
| `evals/` | 150 labelled emails, scoring and results |
| `tests/` | Automated tests |
| `data/` | The documents the agent answers from |

## Limits

- Only 27 of the 100 development emails have been scored on this version, because Groq's free plan limits requests per day.
- The 50 held-out emails have not been scored, so results on unseen emails are unknown.
- The reason given for a handoff can be wrong. One test about a burn was labelled as a refund request, not an injury.
- Replies are approved in Gmail. The dashboard can't edit or approve them.
- Emails that arrive while nothing is running are missed if they are older than `LOOKBACK_HOURS` (8 by default) at the next scan.

## Credits

This project began as an adaptation of [langgraph-email-automation](https://github.com/kaymen99/langgraph-email-automation) by kaymen99, and its overall flow of classify, retrieve, write and proofread comes from there. The code has since been rewritten, with help from Claude Code.

Maintained by [Sanchit Garg](https://github.com/sanchitgarg23).
