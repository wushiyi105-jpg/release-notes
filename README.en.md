# Release Notes

[![test](https://github.com/wushiyi105-jpg/release-notes/actions/workflows/test.yml/badge.svg?branch=master)](https://github.com/wushiyi105-jpg/release-notes/actions/workflows/test.yml)

**A release-notes workbench for turning a PR/commit list into a user-facing release note, with compatibility warnings, a maintainer view, and a traceable source for every change.**

Release Notes handles one concrete moment: what changed in this release, what users must do before upgrading, and which PR or commit each line came from. The input is a CSV with `change_id, source_kind, source_id, title, description, category, impact, compat, url`; the output is a user note, maintainer note, change table, source table, manifest, and deterministic ZIP.

## The seed data

The seed is a fictional two-release record. The UI, CLI, `examples/`, and `/health` all read the same database result:

- **Current release** `REL-20261205` / `v0.3.0`, "更清楚的导出，更稳妥的升级", `draft`, revision `4`, previous `v0.2.4`, planned `2026-12-05`, source range `2026-11-18..2026-12-01`.
- **Previous release** `REL-20261121` / `v0.2.4`, "导出稳定性与安装修复", `confirmed`, revision `3`, previous `v0.2.3`, planned `2026-11-21`.
- **14 sources merged into 12 changes**: `C-01` to `C-12`. `C-02` merges PR #142 with commit `f2a9c31`; `C-04` merges PR #144 with commit `e4b7d20`.
- **Counts**: 14 sources, 12 changes, 2 merged, 10 user-visible, 3 compatibility items, 1 needs review, 1 internal-only, 1 blocker.
- **Three compatibility changes**: `C-03` removes the v1 export endpoint, `C-04` renames `EXPORT_DIR` to `REPORT_DIR`, `C-05` makes CSV dates ISO 8601.
- **Current blocker**: `C-07` "补充 Docker 安装说明" has an empty `description` and status `needs_review`; it blocks confirmation.
- **Internal-only**: `C-08` "升级 Markdown 渲染依赖".
- Every seed link is under `https://example.com/release-notes/...`. These are demo URLs, not real PRs.

## Run

```powershell
uv sync --locked --default-index https://pypi.org/simple
uv run python -m release_notes seed --reset
uv run python -m release_notes web --port 8000
```

Open `http://127.0.0.1:8000`.

- Database: `data/release-notes.db`; override with `RELEASE_NOTES_DB`.
- `seed --reset` clears business tables and recreates the sample. Do not run it against real release records.
- A legacy database with only a `records` table gets the new release tables created by `init_db()` while old records stay readable; for a managed upgrade, run `alembic upgrade head` (`0001` → `0002`).

Other commands:

```powershell
uv run python -m release_notes summary
uv run python -m release_notes doctor
uv run python -m release_notes export --out examples
uv run python -m release_notes demo --json
```

Current `doctor` output:

```text
version=0.1.5 status=ok release=v0.3.0 changes=12 sources=14 compat=3 needs_review=1 blockers=1
```

## Main flow

1. **Import** `/app/import`: version, title, previous version, planned date, source range, and a CSV pasted or uploaded. Multiple rows with the same `change_id` are merged; every source link is kept. Missing columns, invalid categories, duplicate sources, or bad dates return a specific error and do not persist.
2. **Workbench** `/app`: the left column lists 12 changes in source order with source rows, impact, and compatibility note; the right column is a preview of the user note from the same result. The top shows 14/12/3/1 and the blocker.
3. **Edit** `/app/releases/{release_id}/changes/{change_id}`: title, raw description, category, impact, compatibility, user text, maintainer note, and status. Saving advances the release revision; a stale page gets 409 and does not overwrite.
4. **Confirm** `/app/releases/{release_id}/confirm`: disabled while a blocker exists. `C-07` must be completed before confirmation. A confirmed release becomes read-only.
5. **Export** `/app/releases/{release_id}/export`: the user note keeps readable outcomes and upgrade actions; the maintainer note keeps all sources, internal changes, and blockers. Both files, both CSVs, the manifest, and the ZIP come from one computation.
6. **History** `/app/releases`: the confirmed `v0.2.4` and the `v0.3.0` draft. Legacy `/app/run`, `/app/records/{id}`, `.csv`, and `.md` routes from v0.1.1 remain readable.

## Real artifacts

`examples/` is generated from the current seed database:

```text
examples/
  user-notes.md          user note, 10 visible changes + 3 upgrade warnings
  maintainer-notes.md    full 12 changes + internal item + blocker
  changes.csv            12 changes with category, impact, compat, status
  source-changes.csv     14 source-to-change rows
  manifest.json          product version, release, counts, 12 changes, sources
  SHA256SUMS.txt         SHA-256 of 6 files
  release-pack.zip       deterministic 6-entry archive
```

Current sizes and hashes:

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `user-notes.md` | 2854 | `97d62d4621d13c6d985952b7582777675bcb9f2c893b3fe827d9877d3476d80d` |
| `maintainer-notes.md` | 5195 | `aa6f7e55e3c3fb94b745eeed3ca94d9772e4afb77e8e00e42a35528a81da92f6` |
| `changes.csv` | 2015 | `b0cb6e0ce22b300cf78700c17cc3dfe9050ca8eee9cded154ec2155e9cbf0861` |
| `source-changes.csv` | 3269 | `a78af7e70592bded21d3b52759fca2f16cf7795d8ff8d54f10ff1e1288776ab0` |
| `manifest.json` | 7418 | `7efa121734c2812793a3c5a3599401fe6e0a30b63a862fb74d981220bb151552` |
| `release-pack.zip` | 8200 | `3b90ea94ce68c0cd93280deef290ed42599851fbb7e90fdc13a3492354fecab5` |
| `SHA256SUMS.txt` | 492 | recomputed on export |

The ZIP contains six entries: `SHA256SUMS.txt`, `changes.csv`, `maintainer-notes.md`, `manifest.json`, `source-changes.csv`, `user-notes.md`. A domain test exports the same state twice and asserts identical bytes.

## Rules and boundaries

- Pure rules live in `release_notes/domain/release.py`: CSV parsing, merge by `change_id`, normalization of category/impact/compat, validation, stats and blockers, user/maintainer Markdown, changes CSV, source-changes CSV, manifest, deterministic ZIP, and SHA-256.
- Categories: `breaking / feature / fix / perf / docs / internal`. Impact: `all / api / self_hosted / internal`. Compatibility: `none / breaking / deprecated`.
- Merging is only by `change_id`; title similarity is never used to guess a merge.
- The user note excludes `internal` and `needs_review`. The maintainer note keeps all changes and lists internal items, missing descriptions, and blockers.
- `compat=breaking` requires an upgrade action; `status=included` requires a raw description and user text. Otherwise the change is saved as `needs_review` and blocks confirmation.
- No GitHub API calls, no automatic Release creation, and no "is it safe to ship" decision. This version organizes and checks the note.
- Legacy records stay in the same SQLite `records` table. New tables are `releases / changes / source_refs / release_exports / activity_log / assistant_drafts`.

## AI assistant

`/app/assistant` turns a release blurb or commit list into field candidates and change CSV rows. Every output is marked "needs review" and never writes the official release directly; the user returns to the import form and goes through the same validation.

`/app/settings/ai` stores an OpenAI-compatible base URL, model, and key. The key is encrypted locally with Fernet and only the last four characters are shown. Saving does not call the model; only "test connection" sends one minimal request. Missing config, auth failure, rate limit, timeout, empty content, and invalid JSON each have an explicit state, and manual entry remains available. CI makes no third-party model calls. Real model access requires your own key.

## Engineering

FastAPI + Jinja2 + SQLite + SQLAlchemy 2.x + Alembic + Pydantic + Typer, Python ≥3.10.

```text
release_notes/domain/     CSV, merge, category, compat, stats, Markdown, ZIP
release_notes/app/        release use cases, field candidates, legacy compat
release_notes/ports/      Store and ModelClient protocols
release_notes/adapters/   SQLAlchemy/SQLite, OpenAI-compatible client
release_notes/iface/      FastAPI routes, product config, Fernet settings
```

Local checks:

```powershell
uv run ruff check .
uv run mypy release_notes
uv run pip-audit
uv run pytest --cov=release_notes --cov-report=term-missing --cov-fail-under=70
uv run alembic upgrade head
```

Current local result: `33 passed`, coverage `81.25%`, mypy `21 source files` clean, ruff clean, pip-audit `No known vulnerabilities found`. The same suite also passes on Python 3.10.22 (`32 passed`).

CI runs Python 3.10 / 3.12 with locked dependencies, Ruff, mypy, pip-audit, pytest + coverage (≥70%), an empty-database migration, seed, `doctor`, and real export assertions. A tag builds the GHCR image and publishes Release assets including the same-commit JUnit and evidence archive.

Published [v0.1.4 Release](https://github.com/wushiyi105-jpg/release-notes/releases/tag/v0.1.4); the image `ghcr.io/wushiyi105-jpg/release-notes:0.1.4` is built from the same tag. This patch adds a visible settings-save notice, refresh behavior and desktop/mobile evidence; business logic, migrations and export format are unchanged.

## Known limits

- Local single-user app. No login, roles, or signed audit trail.
- The seed is fictional; `example.com` links are not real PRs.
- No GitHub API, automatic PR/commit ingestion, or GitHub Release publishing. CSV import and manual editing are the entry points.
- Real model access is not verified with a developer key. Real user trials, weak networks, mobile keyboards, Safari, and older Android still need testing.
- The sample covers one main flow. Parallel releases, CSV files larger than 1 MB, and attachment storage are out of scope.

## UI evidence

Real Chromium screenshots from the local app, not mockups:

![Workbench 1280](assets/shots/02-workbench-1280.png)

![Import and minimum CSV 1280](assets/shots/03-import-1280.png)

![Dual export 1280](assets/shots/08-exports-1280.png)

![Mobile export 390](assets/shots/09-exports-390.png)

- 31 screenshots cover the landing page, workbench, import, change edit, export, AI assistant, model settings, release list, confirmed release, 400, a real 409, 404, settings save/refresh, and 768/390/360 widths.
- At 1280 / 768 / 390 / 360 the page `scrollWidth` equals `innerWidth`; there is no page-level horizontal overflow. The export file table scrolls inside its container at 390 (table 620, container 324) and keeps its header.
- `assets/demo.gif` is a real 390×844 browser flow: landing → workbench → expand change → edit → save → export → user-note download → workbench, 8 frames.
- Metrics are in `assets/shots-metrics.json`; the list and 409 notes are in `docs/UI-EVIDENCE.md`.

## Author

Luo Zhizhi · GitHub [@wushiyi105-jpg](https://github.com/wushiyi105-jpg) · 15071889700

## License

MIT.
