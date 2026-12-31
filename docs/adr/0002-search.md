# 2. How search combines meaning and keywords

Date: 2026-12-28. Status: accepted.

## Decision

- Rank a bot's chunks by meaning, using vectors.
- If the question has words containing a digit, such as `KL-4821` or `6203`, also rank by exact match on those words.
- Combine the two lists with reciprocal rank fusion and keep the best 5.
- After the first message, also search for the previous question and the new one together, and combine the two results in the same way.

## Why

We compared the options on 61 answerable questions about three businesses, and on 60 about a made-up price list of 500 products. Scores are how often a correct chunk was in the top 5, then how often it was first.

| | Sections (61) | Codes (40) | Names in the list (20) |
|---|---|---|---|
| Meaning only | 56, 50 first | 22, 6 first | 8, 2 first |
| Plus every word | 57, 45 first | 37, 14 first | 13, 2 first |
| Plus words with a digit | 56, 47 first | 40, 38 first | 9, 1 first |

Matching every word pushed right answers down, because words like "do you" and "hai" match everywhere.

Follow-ups such as "how much?" mean nothing alone. We compared the options on 28 made-up pairs of questions. Scores are how often a correct chunk was in the top 5.

| | Follow-ups (16) | Change of subject (12) |
|---|---|---|
| New message only | 11 | 12 |
| Previous question and new message as one search | 16 | 10 |
| Both, combined | 16 | 12 |

Asking the model to rewrite the question first would add a paid call and a delay to every message.

## Limits

- **Product names in a long list are often missed** (9 of 20). Chunks of 250 characters found 12, but would break ordinary text into fragments. Revisit with a real customer's price list.
- 5 of 28 Hinglish questions still miss, mostly dental words such as "daant". A better embedding model is the likely fix.
- Only one earlier question is used. A long run of short follow-ups can still lose the subject, and then the model has to search again.
- The questions and the price list are invented. Replace them with real ones when we have them.

## Running the test

With the local database and Ollama running:

```powershell
cd services/api
uv run python ../../evals/run.py
```

It fails if a target is missed, and leaves nothing in the database.
