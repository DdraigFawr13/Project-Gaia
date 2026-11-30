# 03 Garden sonification (`garden-voice`)

Garden sensors drive a software synthesizer, live or as a time-compressed replay of a logged day. Scope, requirements and milestones: [CHARTER.md](CHARTER.md).

## State (2026-11-30)

- Mapping core for M2 built and tested against synthetic data: transforms, scale quantizer, preset loader ([traceability](docs/traceability.md)).
- Decisions: [docs/decisions/](docs/decisions/). D-01 accepted (native firmware), D-03 accepted (code-based synthesis). D-02, D-04 and D-05 can wait.
- M0/M1 [parts list](docs/wiring/parts-list.md) and [wiring table](docs/wiring/wiring-table.md) wait for owner review. Nothing is bought.

## Run

Needs Python 3.11 or later; no packages to install. From `host/`:

```
python -m unittest discover -s tests -t .                       # tests (about 3 s)
python synthetic_day.py --out ../data/synthetic-24h.csv          # 345,600-row synthetic day
python -m mapper ../presets/example-garden-day.toml              # run a preset over the synthetic day
```

## Layout

| Folder | Holds |
|---|---|
| `docs/decisions/` | One file per open or settled decision |
| `docs/log/` | Dated work log |
| `docs/wiring/` | Parts list and wiring table |
| `firmware/` | Node firmware (after D-01) |
| `host/mapper/` | Transforms, scale quantizer, preset loader, engine |
| `host/logger/` | Logger (M1) |
| `host/tests/` | Unit tests |
| `presets/` | Mapping configuration files (TOML) |
| `data/` | Small sample logs; generated CSVs are git-ignored |
| `pieces/` | Rendered audio and video notes |
