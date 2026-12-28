# 1. Embedding model

Date: 2026-12-28. Status: accepted.

## Decision

- Use `embeddinggemma` through Ollama for development.
- Call it through the OpenAI-style `/v1/embeddings` API, with the address, model and key in settings. Production can then use a paid provider without code changes.
- Store 768-number vectors. A production model must be able to return that size.
- Choose the production model before the first real customer, and run it through this same test first.

## Why

73 questions written for three made-up businesses, 61 of them answerable. The score is how often the right section was in the top 5.

| | embeddinggemma | e5-base | e5-small | Target |
|---|---|---|---|---|
| English (18) | 100% | 100% | 94% | |
| Hindi (15) | 100% | 93% | 93% | |
| Hinglish (28) | 79% | 68% | 68% | 75% |
| All answerable (61) | 90% | 84% | 82% | 85% |
| Right section first | 84% | 59% | 57% | |

Repeat runs gave the same accuracy. BGE-M3 was not tested: `embeddinggemma` met the targets, and production may use a paid model.

## Limits of this test

- We wrote the questions ourselves. Replace them with real ones when we have them.
- Hinglish passes narrowly: 22 of 28. Two more misses would fail it.
- It covers vector search only. For the full search, see [0002](0002-search.md).

## Consequences

- Vectors from different models cannot be mixed. Changing the model means indexing every document again, so each document records the model it used.
- With a paid provider, customers' documents and visitors' questions are sent to that provider. The privacy notice must say so.
- If we host `embeddinggemma` in production instead, Google's Gemma terms for hosted services apply. Check them first.

## Running the test

`embeddinggemma` needs Ollama. The e5 models need `onnx/model.onnx` and `onnx/tokenizer.json` from Hugging Face, saved in `evals/.cache/e5-small` and `evals/.cache/e5-base`:

- `intfloat/multilingual-e5-small` at `614241f622f53c4eeff9890bdc4f31cfecc418b3`
- `intfloat/multilingual-e5-base` at `d128750597153bb5987e10b1c3493a34e5a4502a`

```powershell
cd evals
uv run compare.py embeddinggemma
```
