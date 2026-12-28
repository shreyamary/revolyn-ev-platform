# Testing

## Automated
    python -m unittest -v

The tests use a temporary database and a scripted model, so Ollama is not needed. They check application
behaviour, not how well the real model understands language.

| File | Test |
|---|---|
| `test_app.py` | register and duplicates |
| `test_app.py` | rule update is used at once |
| `test_app.py` | blocked slot hides vehicle and conflicts are rejected |
| `test_app.py` | validation and stock protection |
| `test_app.py` | provider outcomes |
| `test_app.py` | roles privacy and logout |
| `test_core.py` | competing and repeat |
| `test_core.py` | decline privacy and same turn |
| `test_core.py` | stock and pins |
| `test_core.py` | agent routing and confirm |
| `test_core.py` | yes after another message does not save |
| `test_core.py` | asks for missing time |
| `test_core.py` | rejects past and invalid times |
| `test_core.py` | summary status alternatives and save failure |
| `test_core.py` | old details are not reused |
| `test_core.py` | missing details return input fields |
| `test_emergency.py` | ticket messages ownership and status |
| `test_emergency.py` | only verified compatible nearby batteries without private details |
| `test_emergency.py` | accept confirm exchange return and privacy |
| `test_emergency.py` | reject and cancel release the battery |
| `test_emergency.py` | two riders cannot hold one battery |
| `test_emergency.py` | danger gets a fixed safety answer without the model |
| `test_emergency.py` | agent searches real data and saves only after yes |
| `test_features.py` | conversion both ways |
| `test_features.py` | summary validation and storage |
| `test_features.py` | distance order radius filter and pin |
| `test_features.py` | admin coordinates are validated |
| `test_features.py` | old database gains map columns and keeps rows |
| `test_features.py` | new chat drops unconfirmed action |
| `test_features.py` | counts fall in the right bar |

## Manual checks with the real model
qwen3.5:4b on Windows, 16 GB RAM, on an earlier single-page version.

| Check | Result |
|---|---|
| Missing time is asked for | Passed |
| Time changed before confirming; final choice saved | Passed (VB-1003) |
| Unserved PIN, and provider with no stock | Passed |
| Complaint declined, then submitted | No row, then CP-1001 (open) |
| Covered and uncovered rule questions | Passed |
| Battery reserved and remaining stock | BB-1001; 3 units became 2 |

## Not covered
- The emergency agent and record-lookup tools have automated tests or walkthroughs with a scripted model only;
  no real-model results are recorded here.
- No load, security penetration or cross-browser testing.
