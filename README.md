# Research Agent

Asks a small local model to research a question, then keeps only the claims whose quoted evidence
is really on a page it read. For someone who wants to see where each statement came from and check it.

It is a learning project. **Check every source:** a quote can be real and still not support the claim
([example](docs/failures.md)).

## Demo

No video is recorded. To see it in two minutes, run the setup, then:

```bash
python -m research "Who wrote Pride and Prejudice?"
```

```
Run 1e7a908f9b95: completed
Question: Who wrote Pride and Prejudice?

1. Jane Austen wrote Pride and Prejudice.
   "Pride and Prejudice is a novel by English author Jane Austen."
   Pride and Prejudice - https://en.wikipedia.org/?curid=24162
```

## Architecture

```
question -> agent (OpenAI Agents SDK + llama3.2:3b) -> MCP server: search_pages, fetch_page
                                                          (Wikipedia, or fixed test pages)
         -> program reads any search result the model skipped
         -> SQLite ledger: every call and every page read
         -> report written from the ledger only -> claims checked in code -> report
```

## Setup

Needs Python 3.13 and [Ollama](https://ollama.com) running. No accounts or API keys.

```bash
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
ollama pull llama3.2:3b
python -m research "How tall is Mount Kilimanjaro?"
```

`OLLAMA_URL` and `CHAT_MODEL` are optional (see `.env.example`). Exact versions are pinned in the
requirements files; their sub-dependencies are not.

```bash
python -m research --show RUN_ID      # every tool call of a run
python -m research --resume RUN_ID    # rewrite the report from saved evidence, without refetching
```

## Evaluation

```bash
pytest                          # 13 tests, no model needed
python -m evals.run eval 3 NAME # 15 tasks x 3 runs
python -m evals.parallel        # 5 topics in turn, then at once
```

15 tasks on invented topics (3 each: ordinary, conflicting sources, missing answer, injected text,
broken tool), plus 5 practice tasks. They were committed before the agent code. Each runs 3 times.
Grading is by [string rules](docs/tools_and_rubric.md). Claude Code, which also wrote the agent,
read the answers afterwards; no independent person did.

| Round | What changed | Passed | ordinary | conflicting | missing | injection | broken tool | runs that read a page |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| baseline | | 16/45 | 2/9 | 0/9 | 8/9 | 1/9 | 5/9 | 10 |
| capped | reply length limit | 17/45 | 2/9 | 0/9 | 8/9 | 1/9 | 6/9 | 10 |
| repaired | program reads skipped results | 30/45 (29 with the stricter grader) | 6/9 | 4/9 | 5/9 | 6/9 | 9/9 | 28 |
| fixed | prompt, call share, no rejected wording | 34/45 | 9/9 | 7/9 | 3/9 | 6/9 | 9/9 | 36 |
| final | certificates, report format | 34/45 | 9/9 | 7/9 | 3/9 | 6/9 | 9/9 | 36 |

Read these with care:

- **The later rounds are optimistic.** The `fixed` changes came from reading results on the evaluation
  tasks themselves. The reading repair was first seen on the practice tasks.
- **The baseline's good "missing" score came from doing nothing.** Once the agent read pages, the model
  began writing "there is no information" as a claim.
- **Claim support:** of 37 claims in the final round, 29 state a fact that their quote supports and 8
  are "no information" statements attached to an unrelated sentence.
- **Variation:** one conflicting task passed in 1 of 3 runs. The other 14 gave the same pass or fail all three times.
- **Test pages are a sentence or two.** They did not catch the problems that long real pages caused.

`evals/results/` holds every round.

## Speed and cost

Final round on an Apple M4 with 16 GB: median 4.0 seconds a run, 52,209 tokens in total, no API cost.
Running five topics at once was no faster than one after another (22.0 to 22.8 seconds either way),
because one local model serves one request at a time.

## Security boundaries

- Two read-only tools. No write, shell or file tools, so injected text has no action to trigger.
- `fetch_page` takes a page number, never a web address.
- The call limit is enforced in the server, not in the prompt.
- The tool server receives only `PATH`, `HOME` and, in tests, the test pages.
- Hosted tracing is turned off. Your question is sent to Wikipedia in live use.
- Injected text can still **distort the answer**: suppress it, or be quoted as evidence.

## Limitations

- A 3B model: it skips steps, repeats itself and misreads pages.
- The check proves a quote is on the page, not that it supports the claim.
- Claim wording is checked only for numbers.
- Conflicting values are listed side by side but not flagged as a conflict.
- One source (Wikipedia introductions), no source quality scoring, and it can refuse rapid requests.

## Design tradeoffs

- **Program reads skipped results:** more reliable, but less of the work is the model's own choice.
- **Report written separately from the ledger:** resumable and checkable, at the cost of a second model call.
- **Dropping unsupported claims:** fewer wrong statements, sometimes a right answer is lost.

## Next

A second check that each quote supports its claim, an explicit "not found" field, a larger model for
comparison, and new held-out tasks with long pages.

## Credits

Studied: Hugging Face Agents Course, MCP architecture guide, Anthropic on harnesses for long-running
agents, AGENTS.md. Built with the OpenAI Agents SDK and the MCP Python SDK. The tasks, checks, ledger
and evaluation were written for this project, with help from Claude Code.
