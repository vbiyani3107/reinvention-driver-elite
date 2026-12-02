# Reinvention Driver Elite

Re-imagining the deal approval process at Nexlara Technologies: the RDE pod capstone (full-day design sprint + prototype build).

**The idea:** most Nexlara deals aren't lost at approval; they're lost before anyone presses submit. 41 of 49 rejected quotes in the sample data failed on things a system could catch first. Reinvention Driver Elite catches problems before submission, explains them in plain language, auto-approves simple deals, and keeps people in charge of real decisions.

## Folder structure

| Folder | What's in it |
|---|---|
| `brief/` | The case as given: participant brief, intro deck, original data zip |
| `data/appendix-sample-data/` | The Appendix A synthetic CSVs, unzipped |
| `docs/playbook/` | The full playbook page (`nexlara-deal-approval.html`), 16 steps from "start here" to the brief check |
| `docs/team/` | Our pod roster (`rde-pod-roster.md`): who holds which RDE role |
| `docs/` | The story essay, the prototype blueprint and the business case |
| `analysis/` | Scripts behind every number in the playbook, and their saved output |
| `prototype/` | The working demo (not built yet) |

## Our pod (RDE Pod 1)

| Who | Role |
|---|---|
| Aymedy Galias | Pod Lead (also Change Lead) |
| A. Kasperek-Karwowska | Process FDE: Domain & Process Reinventor (also Value Architect) |
| Vinaykumar Biyani | Platform Architect (Ecosystem Architect), also Full-Stack FDE (Azure) |
| Sowmya Pillai | Data Specialist |
| Neil McKenzie | Full-Stack FDE (Azure) |

Full mapping to the RDE pod model: [docs/team/rde-pod-roster.md](docs/team/rde-pod-roster.md).

## Run the analysis

Python 3, standard library only:

```bash
python3 analysis/derived_metrics.py   # the three metrics the brief requires
python3 analysis/explore.py           # all other findings used in the playbook
python3 analysis/business_case.py     # regenerates docs/business-case.md
python3 analysis/export_business_case.py  # Excel and Word copies (needs openpyxl, python-docx)
```

## Status

| Deliverable | Status |
|---|---|
| Diagnosis, story, future-state workflow, value logic, pod roles, pitch order | Done (playbook) |
| Working demo, end to end | Not built (see `docs/prototype-blueprint.md`) |
| Architecture diagram | Not drawn |
| Business case figures (investment, run cost, payback) | Done ([docs/business-case.md](docs/business-case.md); Excel and Word copies alongside) |
| Pitch deck (5–7 slides) | Not built |

The full gap list is Step 16 of the playbook.

All data is synthetic; all names are fictional.
