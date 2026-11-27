# dalang-dict-authoring

Utilities and repo template for building DaLang dictionaries (the Yomitan format and the DaKanji formats for examples, audio, radicals, stroke order and dictionaries with extensions) and assets like deinflection rules.

* **[Repo standard](docs/repo-standard.md)**: the rules every dictionary repo follows (naming, layout, tooling, sources, index.json, formats, assets, packaging, validation, CI and releases).
* **Copier template** (`copier.yml`, `template/`): creates new dictionary repos that follow the standard and keeps them in sync with it.
* **Reusable workflows** (`.github/workflows/dict-ci.yml`, `dict-release.yml`, `dict-update.yml`): CI, releases and automatic source updates of the dictionary repos.
* **`dalang_dict` package** (`src/dalang_dict/`): locked source downloads, index.json, banks, validation per format, packaging and release manifests.
* **Schemas** (`src/dalang_dict/schemas/`, see its [README](src/dalang_dict/schemas/README.md)): the formats DaLang imports, one folder per DaLang version (`v4/`: Yomitan's and DaKanji's own), plus Yomitan's current schemas in `upstream/yomitan/`, synced weekly by `.github/workflows/sync-yomitan-schemas.yml`.

## New dictionary repo

``` bash
uvx copier copy --trust gh:dariyooo/dalang-dict-authoring <repo-name>
```

Copier asks for the repo name (`{script}-{content}-{target}`, e.g. `kanji-jlpt-levels-yomitan`), a description and a few defaults.
Afterwards fill in the sources and `build_banks()` in `{module}/build.py`.

## Update an existing repo

``` bash
uvx copier update --trust
```

This applies changes of the template (tooling, workflows, `.gitignore`, ...) and keeps the repo's own code
(`build.py`, `{module}/`, `tests/`, `README.md`), which the template only creates once.

## Sync the Yomitan schemas manually

Updates `schemas/upstream/yomitan/` and lists the schemas that differ from the latest version folder.

``` bash
uv run scripts/sync_yomitan_schemas.py
```

## Development

This repo is worked on inside the DaLang monorepo, as its submodule `modules/dalang/dalang-dict-authoring`; there is no
separate clone. Every change to the formats, the schemas, the package or the template is made there: `git switch main`
in the submodule first (DaLang checks it out detached at a tag), commit and push here, and after a release DaLang commits
the new tag as its pointer.

``` bash
uv run ruff check .          # lint
uv run ruff format .         # format
uv run pyright               # type check
uv run pytest                # tests
```

## Release

Bump `version` in `pyproject.toml`, then push a matching tag (`v0.1.0` for version `0.1.0`).
`.github/workflows/release-wheel.yml` runs the checks, builds the wheel and sdist and attaches them to a GitHub release of the tag.
Dictionary repos pin the package and the reusable workflows to that tag.
