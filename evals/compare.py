"""Compare embedding models on finding the right section for each question.

Usage: uv run compare.py MODEL

Run one model at a time, so the memory figure covers only that model.
"""

import json
import sys
import time
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path
from urllib.request import Request, urlopen

import numpy as np
import onnxruntime
import psutil
from tokenizers import Padding, Tokenizer, Truncation

HERE = Path(__file__).parent

Embed = Callable[[list[str]], np.ndarray]

# The text each model expects before questions and passages.
PREFIXES = {
    "embeddinggemma": ("task: search result | query: ", "title: none | text: "),
    "e5-small": ("query: ", "passage: "),
    "e5-base": ("query: ", "passage: "),
}


def load_ollama(model: str) -> Embed:
    def embed(texts: list[str]) -> np.ndarray:
        body = json.dumps({"model": model, "input": texts}).encode()
        request = Request("http://127.0.0.1:11434/api/embed", body)
        with urlopen(request, timeout=300) as response:
            return np.array(json.load(response)["embeddings"])

    return embed


def load_e5(model: str) -> Embed:
    folder = HERE / ".cache" / model
    tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json")).compile()
    padding = Padding(pad_id=1, pad_token="<pad>")
    truncation = Truncation(max_length=512)
    session = onnxruntime.InferenceSession(folder / "model.onnx")
    input_names = {i.name for i in session.get_inputs()}

    def embed(texts: list[str]) -> np.ndarray:
        encoded = tokenizer.encode_batch(texts, padding=padding, truncation=truncation)
        ids = np.array([e.ids for e in encoded])
        mask = np.array([e.attention_mask for e in encoded])
        inputs = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
        hidden = session.run(None, {k: v for k, v in inputs.items() if k in input_names})[0]
        # The text's vector is the average over its real tokens, ignoring padding.
        return (hidden * mask[..., None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)

    return embed


def load_sections(path: Path) -> dict[str, str]:
    """Split a business's file into {heading: heading and text}."""
    parts = path.read_text(encoding="utf-8").split("\n## ")[1:]
    return {part.split("\n", 1)[0]: part.strip() for part in parts}


def load_questions(corpus: dict[str, dict[str, str]]) -> list[dict]:
    lines = (HERE / "questions.jsonl").read_text(encoding="utf-8").splitlines()
    questions = [json.loads(line) for line in lines]
    for q in questions:
        if q["expected"] and q["expected"] not in corpus[q["business"]]:
            sys.exit(f"No section called {q['expected']!r} in {q['business']}.md")
    return questions


def evaluate(model: str, corpus: dict[str, dict[str, str]], questions: list[dict]) -> None:
    query_prefix, passage_prefix = PREFIXES[model]
    raw_embed = load_ollama(model) if model == "embeddinggemma" else load_e5(model)

    def embed(texts: list[str]) -> np.ndarray:
        vectors = raw_embed(texts)
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)

    embed(["warm up"])

    start = time.perf_counter()
    passages = {
        name: embed([passage_prefix + text for text in sections.values()])
        for name, sections in corpus.items()
    }
    passage_ms = (time.perf_counter() - start) * 1000 / sum(map(len, corpus.values()))

    ranks = defaultdict(list)
    best_scores = defaultdict(list)
    query_ms = []
    misses = []
    for q in questions:
        start = time.perf_counter()
        vector = embed([query_prefix + q["question"]])[0]
        query_ms.append((time.perf_counter() - start) * 1000)

        scores = passages[q["business"]] @ vector
        headings = np.array(list(corpus[q["business"]]))[np.argsort(-scores)].tolist()
        best_scores[q["expected"] is not None].append(scores.max())
        if q["expected"]:
            rank = headings.index(q["expected"]) + 1
            ranks[q["kind"]].append(rank)
            if rank > 5:
                misses.append(f"    #{rank} {q['question']} -> {q['expected']} (got {headings[0]})")

    print(f"\n{model}")
    ranks["all"] = [rank for group in list(ranks.values()) for rank in group]
    for kind, group in ranks.items():
        top1, top5 = (np.mean(np.array(group) <= n) for n in (1, 5))
        print(f"  {kind:9} n={len(group):2}  first: {top1:4.0%}  top 5: {top5:4.0%}")
    print(f"  best score, answerable:   {np.percentile(best_scores[True], [10, 50, 90]).round(3)}")
    print(f"  best score, unanswerable: {np.percentile(best_scores[False], [10, 50, 90]).round(3)}")
    print(f"  question: {np.median(query_ms):.0f} ms, passage: {passage_ms:.0f} ms")
    if model != "embeddinggemma":  # Ollama runs in its own process; use "ollama ps" for it.
        print(f"  memory: {psutil.Process().memory_info().rss / 1e6:.0f} MB")
    print("  missed the top 5:", *misses or ["none"], sep="\n")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    corpus = {path.stem: load_sections(path) for path in sorted((HERE / "corpus").glob("*.md"))}
    questions = load_questions(corpus)
    if len(sys.argv) != 2 or sys.argv[1] not in PREFIXES:
        sys.exit(f"Choose one model: {', '.join(PREFIXES)}")
    evaluate(sys.argv[1], corpus, questions)
