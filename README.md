# Reinvention Driver Elite

**Project First Yes:** re-imagining the deal approval process at Nexlara Technologies, the Reinvention Driver Elite (RDE) pod capstone (full-day design sprint + prototype build).

**The idea:** most Nexlara deals aren't lost at approval; they're lost before anyone presses submit. 41 of 49 rejected quotes in the sample data failed on things a system could catch first. First Yes catches problems before submission, explains them in plain language, auto-approves simple deals, and keeps people in charge of real decisions.

## Folder structure

| Folder | What's in it |
|---|---|
| `brief/` | The case as given: participant brief, intro deck, original data zip |
| `data/appendix-sample-data/` | The Appendix A synthetic CSVs, unzipped |
| `docs/playbook/` | The full playbook page (`nexlara-deal-approval.html`), 16 steps from "start here" to the brief check |
| `docs/` | The story essay and the prototype blueprint |
| `analysis/` | Scripts behind every number in the playbook, and their saved output |
| `prototype/` | The working demo (not built yet) |

## Run the analysis

Python 3, standard library only:

```bash
python3 analysis/derived_metrics.py   # the three metrics the brief requires
python3 analysis/explore.py           # all other findings used in the playbook
```

## Status

| Deliverable | Status |
|---|---|
| Diagnosis, story, future-state workflow, value logic, pod roles, pitch order | Done (playbook) |
| Working demo, end to end | Not built (see `docs/prototype-blueprint.md`) |
| Architecture diagram | Not drawn |
| Business case figures (investment, run cost, payback) | Framework only |
| Pitch deck (5–7 slides) | Not built |

The full gap list is Step 16 of the playbook.

All data is synthetic; all names are fictional.
