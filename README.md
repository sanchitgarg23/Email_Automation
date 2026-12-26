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
    Screen --> Classify
    Classify -->|unrelated| Skip
    Classify -->|question| Research[Search company knowledge]
    Classify -->|complaint or feedback| Write
    Research --> Write
    Write --> Review
    Review -->|changes needed| Write
    Review -->|approved| Draft[Save Gmail draft]
    Review -->|out of tries| Person
```

- **No duplicates:** an SQLite log records every email, so repeat scans don't handle it twice.
- **Failures are visible:** a failed email is recorded with its reason and tried up to three times in total. The rest of the inbox carries on.
- **Reviewed against the facts:** the reviewer sees the same company facts as the writer.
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
| `streamlit run app.py` | Dashboard at http://localhost:8501 |
| `python -m support_agent scan` | Checks Gmail once |
| `python -m support_agent watch` | Keeps checking Gmail |
| `python -m support_agent index` | Updates the search index |
| `python -m support_agent serve` | HTTP API at http://localhost:8000/docs |

The dashboard has no login, so it only listens on your machine. The API needs `API_TOKEN` in `.env`, sent as `Authorization: Bearer <token>`.

To change what the agent knows, edit the `.txt` and `.md` files in `data/`. The index updates itself on the next run.

## Test it

```bash
pip install -r requirements-dev.txt
pytest
```

The tests use a fake model and mailbox, so they need no keys. One file uses the real search model, which is downloaded the first time (about 80 MB). The tests check the workflow, not the quality of the model's answers.

## Results so far

**Partial:** 56 of 100 development emails so far, with every label checked by a person. Brackets show the 95% interval.

| Measure | Result |
|---|---|
| Correct category | 56 of 56 (94% to 100%) |
| All needed facts found | 21 of 37 (41% to 71%) |
| Drafts with an unsupported claim | 1 of 48 (0% to 11%) |
| Should have gone to a person but did not | 19 of 19 (83% to 100%) |
| Model cost | about $1 per 1,000 emails |
| Model time per email | 0.9 seconds median |

The two weak rows have known causes. The agent does not search company knowledge for complaints, and it has no rules yet for handing risky emails to a person. See the [full report](evals/results/dev.md) and [how it is measured](evals/README.md).

## Not done yet

- The evaluation is only partly run, because Groq's free plan limits requests per day.
- Complaints are not researched, and risky emails are not handed to a person automatically.
- Replies are approved in Gmail. The dashboard can't edit or approve them.
- Emails that arrive while nothing is running are missed if they are older than `LOOKBACK_HOURS` (8 by default) at the next scan.

## Credits

This project began as an adaptation of [langgraph-email-automation](https://github.com/kaymen99/langgraph-email-automation) by kaymen99, and its overall flow of classify, retrieve, write and proofread comes from there. The code has since been rewritten.

Maintained by [Sanchit Garg](https://github.com/sanchitgarg23).
