# Day 1 execution report

30 November 2026

## 1. Overall status

**COMPLETE.** The Windows environment, dedicated local repository, planned architecture and design specifications, official data preparation, chronological partitions, and quality checks are in place. All 41,188 rows were processed from the official archive and independently checked against the four prepared partitions.

## 2. Environment verification

- Workspace and Git root are `D:\Projects\modelguard-ai`. It was empty before initialization and had no Git repository. Work was confined to ModelGuard AI and its temporary verification directory. RouteIQ AI was untouched.
- Microsoft Windows 11 Home, NT build 26300.
- Python 3.12.6 at `C:\Python312\python.exe`. The project interpreter is `.venv\Scripts\python.exe`.
- Git 2.46.2.windows.1, Node v24.19.0, npm 11.17.0.
- Docker CLI 27.2.0, build 3ab4256. The daemon was outside Day 1 validation.
- Windows reported 16,463,352 KiB visible memory (about 15.70 GiB) and 2,675,976 KiB free (about 2.55 GiB) in the later environment snapshot.
- Editable install succeeded. Pytest 8.3.5 and Ruff 0.11.13 ran inside the project environment. Pip's dependency check passed.

## 3. Implementation summary

- Created `AGENTS.md`, `README.md`, `.gitignore`, `.env.example`, `pyproject.toml`, and `configs/data.toml`.
- Implemented the Python dataset CLI in `src/modelguard/data.py` with pinned SHA-256, allowlisted ZIP reads, strict CSV schema and target validation, profiling, deterministic chronological partitioning, explicit holdout access and an output verification mode.
- Created `tests/test_data.py` for unit and fixture integration coverage. Formatted both implementation and test files and fixed import ordering before the first commit. There were no pre-existing project files to modify.
- Created the project blueprint, seven-day roadmap, eight Mermaid architecture diagrams, design system, dataset notes and this report.

## 4. Final directory structure

```text
modelguard-ai/
├── .env.example
├── .git/                         Local repository
├── .gitignore
├── .venv/                        Local environment, ignored
├── AGENTS.md
├── README.md
├── pyproject.toml
├── configs/
│   └── data.toml
├── data/                         Generated and ignored
│   ├── raw/
│   │   ├── bank-additional-full.csv
│   │   └── uci-bank-marketing.zip
│   ├── processed/
│   │   ├── train.csv
│   │   ├── validation.csv
│   │   └── replay.csv
│   ├── holdout/
│   │   └── final_holdout.csv
│   └── manifests/
│       ├── dataset_report.md
│       └── partitions.json
├── docs/
│   ├── ARCHITECTURE.md
│   ├── DATASET.md
│   ├── DAY_01_REPORT.md
│   ├── DESIGN_SYSTEM.md
│   ├── DEVELOPMENT_ROADMAP.md
│   └── PROJECT_BLUEPRINT.md
├── src/
│   └── modelguard/
│       ├── __init__.py
│       └── data.py
└── tests/
    └── test_data.py
```

Tool caches, bytecode and editable-install metadata are omitted from the tree.

## 5. Dataset verification

The official archive was downloaded with curl for workspace preparation. The Python downloader was then separately verified against the same official URL in an empty temporary data directory. [UCI dataset page](https://archive.ics.uci.edu/dataset/222/bank+marketing) · [Official archive](https://archive.ics.uci.edu/static/public/222/bank+marketing.zip)

- File `bank-additional-full.csv` contains 41,188 rows by 21 columns, including 20 original inputs and the subscription target `y`.
- Class distribution is 4,640 `yes` (11.27%) and 36,548 `no` (88.73%).
- All 21 columns have zero blanks. The profiler reports literal `unknown` values by category and retains them. It found 12 exact duplicate rows beyond first occurrences and retained every row.
- `duration` is excluded from all model inputs because it is unavailable before the call ends. The remaining 19 features exclude `y`, which is carried separately as the label in the partition file schema.
- License is CC BY 4.0. Cite Moro, S., Rita, P., & Cortez, P. (2014), *Bank Marketing*, UCI Machine Learning Repository. [Dataset DOI](https://doi.org/10.24432/C5K306) · [License](https://creativecommons.org/licenses/by/4.0/)
- CSV SHA-256 is `74adfc578bf77a7ff4bb1ba4a9f8709d9e3c6907342959c2c8416847e0afb4d8`.
- Archive SHA-256 is `e0bf5f5de5b846e2f18e9d90606637267d46dfa260e0f17bb12e605db5efbeb4`.

## 6. Temporal partition report

Ranges are zero-based, start inclusive and stop exclusive. Independent verification matched each partition row to its corresponding projected source row, checked both label counts and recomputed each SHA-256.

- **Train** `[0, 20594)` · 20,594 records · 963 yes · 19,631 no · 4.68% positive · **PASS**.
- **Validation** `[20594, 26772)` · 6,178 records · 327 yes · 5,851 no · 5.29% positive · **PASS**.
- **Replay** `[26772, 37069)` · 10,297 records · 1,458 yes · 8,839 no · 14.16% positive · **PASS**.
- **Final holdout** `[37069, 41188)` · 4,119 records · 1,892 yes · 2,227 no · 45.93% positive · **PASS**.

Each partition contains both classes. The proposed boundaries were retained. The manifest records every partition digest, range, class distribution, feature count and source metadata. The final holdout is separate from the development partitions, and the path resolver requires explicit final evaluation access.

## 7. Testing and quality

- `.\.venv\Scripts\python.exe -m pytest` collected 13 tests. Passed 13, failed 0, skipped 0.
- `.\.venv\Scripts\python.exe -m ruff check .` passed.
- `.\.venv\Scripts\python.exe -m ruff format --check .` reported three files already formatted.
- `.\.venv\Scripts\python.exe -m pip check` found zero broken requirements.
- Actual-source preparation and verification both reported 41,188 rows. A separate Python CSV and SHA-256 audit confirmed ordered projection, contiguous ranges, label counts, complete coverage and partition hashes.
- Git's staged whitespace check passed. Staged paths, ignore rules and a credential-pattern scan were reviewed before committing.

## 8. Meaningful commands executed

```powershell
Get-Location
Get-CimInstance Win32_OperatingSystem
python --version
(Get-Command python).Source
git --version
node --version
npm.cmd --version
docker --version
git init -b main
python -m venv .venv
curl.exe -fL 'https://archive.ics.uci.edu/static/public/222/bank+marketing.zip' -o data/raw/uci-bank-marketing.zip
.\.venv\Scripts\python.exe -m pip install pytest==8.3.5 ruff==0.11.13
.\.venv\Scripts\python.exe -m pip install -e '.[dev]'
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m modelguard.data
.\.venv\Scripts\python.exe -m modelguard.data --verify
.\.venv\Scripts\python.exe -m modelguard.data --data-dir $fresh
.\.venv\Scripts\python.exe -m modelguard.data --data-dir $fresh --verify
Get-FileHash data/raw/* -Algorithm SHA256
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
git -c safe.directory=D:/Projects/modelguard-ai diff --cached --check
git -c safe.directory=D:/Projects/modelguard-ai commit -m 'Initialize architecture and reproducible dataset pipeline'
git -c safe.directory=D:/Projects/modelguard-ai status --short --branch
git -c safe.directory=D:/Projects/modelguard-ai remote -v
```

`$fresh` was a unique temporary directory. Early preparation used `PYTHONPATH=src` while the editable install was pending. Module verification after installation ran without that override.

## 9. Errors and resolutions

- The initial CIM memory query was denied in the restricted shell. A subsequent authorized CIM query returned Windows edition and memory.
- The restricted shell failed to start after repository creation. Authorized execution restored access. Git then flagged the sandbox-created repository's ownership under the interactive account. Repository commands used a per-command `safe.directory` setting scoped to ModelGuard AI.
- Docker CLI warned that its user configuration was unreadable in the restricted context and still reported its version. No Docker operations were required.
- Ruff flagged import order. Ruff fixed it, formatted the implementation and tests, and passed both checks on rerun.
- The staged credential-pattern search returned Git grep exit code 1, the expected result for zero matches. Git emitted line-ending conversion warnings during staging. The staged whitespace check passed.

## 10. Git checkpoint

- Repository `D:\Projects\modelguard-ai`, branch `main`.
- Foundation commit `64c6b8fb1dd10a8e37e337ea7780efd81d570b7a` with message `Initialize architecture and reproducible dataset pipeline`.
- The foundation checkpoint had a clean working tree when checked. This execution report is recorded in a follow-up local commit so it can cite the immutable foundation hash.
- No Git remote is configured. GitHub creation and publishing remain subject to authorization.

## 11. Acceptance criteria

- **PASS** — Project is independent of RouteIQ AI.
- **PASS** — Development environment was verified.
- **PASS** — Project-specific Python environment works.
- **PASS** — Dedicated local Git repository is initialized.
- **PASS** — `AGENTS.md` is present.
- **PASS** — Project blueprint is documented.
- **PASS** — Seven-day roadmap is documented.
- **PASS** — Eight architecture diagrams are documented.
- **PASS** — Approved three-colour design system is documented.
- **PASS** — Official dataset downloaded successfully.
- **PASS** — Actual dataset schema verified.
- **PASS** — Actual dataset license and source documented.
- **PASS** — Dataset integrity checks performed.
- **PASS** — Temporal partitions created.
- **PASS** — Partition integrity verified.
- **PASS** — Leakage prevention implemented through the feature contract and projected outputs.
- **PASS** — Final holdout isolated through directory and explicit resolver access.
- **PASS** — Preparation pipeline ran successfully with cached and fresh official archives.
- **PASS** — Required tests passed.
- **PASS** — Lint and formatting checks passed.
- **PASS** — Staged-file review found no secrets or generated datasets.
- **PASS** — A meaningful local Git checkpoint exists.

## 12. Known limitations and blockers

The holdout guard prevents accidental use through the partition resolver. Local filesystem access still permits manual access to the holdout or original archive. Source aggregates are part of ingestion acceptance. The file lacks complete per-record timestamps and customer IDs, and availability of the economic indicators at the intended scoring time is unverified. The strong change in positive prevalence across windows is material to later evaluation. No separate reference image was attached, so the design documentation uses the brief's written specification. Day 1 has no open blockers.

## 13. Day 2 readiness

Day 2 can begin after explicit authorization. The verified training and validation partitions, pre-call feature contract, schema and local environment are available. Day 2 will install compatible training and MLflow dependencies and must keep the holdout outside model and threshold selection.
