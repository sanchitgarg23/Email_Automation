# Support Email Agent

Reads support email from Gmail, looks up the facts in your company documents, writes a reply, checks it, and saves it as a **draft** for you to approve. It never sends email.

Built with LangGraph, Groq, ChromaDB, Gmail, FastAPI and Streamlit.

## How it works

Each email gets its own run, so nothing from one customer can reach another.

```mermaid
flowchart LR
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

- **No duplicates:** an SQLite log records every email, so repeat scans don't handle it twice.
- **Failures are visible:** a failed email is recorded with its reason and tried up to three times in total. The rest of the inbox carries on.
- **Knows when to stop:** refunds, faulty items, injuries, legal threats, payment problems and questions the facts don't answer go to a person, with a suggested reply. Nothing is saved to Gmail for these.
- **Shows its sources:** each reply lists the facts it used, and the reviewer checks it against the same facts.
- **Local search:** embeddings run on your machine. Email text and the matching facts are sent to Groq.

## Set up

You need Python 3.11 and a [Groq API key](https://console.groq.com).

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Add your Groq key to `.env`, then try three sample emails without Gmail:

```bash
python -m support_agent demo
```

To use Gmail, set `MY_EMAIL` in `.env`, enable the Gmail API in Google Cloud, and save an OAuth desktop client as `credentials.json` in this folder. The first scan opens a sign-in page.

## Use it

| Command | What it does |
|---|---|
| `python -m streamlit run app.py` | Dashboard at http://localhost:8501 |
| `python -m support_agent scan` | Checks Gmail once |
| `python -m support_agent watch` | Keeps checking Gmail |
| `python -m support_agent index` | Updates the search index |
| `python -m support_agent serve` | HTTP API at http://localhost:8000/docs |

The dashboard has no login, so it only listens on your machine. The API needs `API_TOKEN` in `.env`, sent as `Authorization: Bearer <token>`.

To change what the agent knows, edit the `.txt` and `.md` files in `data/`. The index updates itself on the next run.

## Public demo

```bash
python -m streamlit run public_demo/app.py
```

A separate page that is safe to host. It uses the made-up shop, has no Gmail access and stores nothing visitors type. It shows saved answers, so it works without a key.

To host it on [Streamlit Community Cloud](https://share.streamlit.io), create an app from this repository with `public_demo/app.py` as the main file and Python 3.11. Do not deploy `app.py`, which has no login.

Live runs are off by default. To allow them, add `GROQ_API_KEY = "..."` and `DEMO_LIVE = "true"` to the app's secrets. Each visit gets 2 runs, with 10 a day across all visitors.

## Test it

```bash
pip install -r requirements-dev.txt
pytest
```

The tests use a fake model and mailbox, so they need no keys. One file uses the real search model, which is downloaded the first time (about 80 MB). The tests check the workflow, not the quality of the model's answers.

## Results so far

The first version answered complaints without looking up any policy, and never passed one to a person. Measuring it showed both problems, and this version fixes them. Both versions answered the same 27 development emails, whose labels were all checked by a person.

| Measure | Before | After |
|---|---|---|
| All needed facts found | 11 of 19 | **18 of 19** |
| Should have gone to a person but did not | 9 of 9 | **0 of 9** |
| Went to a person needlessly | 0 of 18 | 0 of 18 |
| Correct category | 27 of 27 | 27 of 27 |
| Drafts with an unsupported claim | 1 of 23 | 2 of 14 |
| Model cost per 1,000 emails | $0.97 | $1.34 |

**Read these with care.** The sample is small, and these emails guided the changes, so expect lower scores on new ones. Unsupported claims did not improve. The judge also misses some mistakes: one reply suggested two £25 gift cards to make £75. See the [comparison](evals/results/comparison.md), the [full report](evals/results/dev.md) and [how it is measured](evals/README.md).

## Not done yet

- The evaluation is only partly run, because Groq's free plan limits requests per day.
- The 50 held-out emails have not been scored, so results on unseen emails are unknown.
- Replies are approved in Gmail. The dashboard can't edit or approve them.
- Emails that arrive while nothing is running are missed if they are older than `LOOKBACK_HOURS` (8 by default) at the next scan.

## Credits

This project began as an adaptation of [langgraph-email-automation](https://github.com/kaymen99/langgraph-email-automation) by kaymen99, and its overall flow of classify, retrieve, write and proofread comes from there. The code has since been rewritten.

Maintained by [Sanchit Garg](https://github.com/sanchitgarg23).
