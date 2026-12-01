import datetime
import hashlib
import http.server
import json
import threading
import urllib.error
import zipfile

import pytest

from dalang_dict import (
    GitHubFile,
    GitHubReleaseAsset,
    GitHubRepo,
    Url,
    Vendored,
    build_index,
    fetch,
    manifest_changed,
    package_dictionary,
    release_changed,
    release_notes,
    sources,
    update_sources,
    used_sources,
    validate_dictionary_dir,
    write_banks,
)
from dalang_dict.sources import load_lock


def test_build_index_points_to_latest_release():
    index = build_index("Test", "owner/repo", "Test_Dict", revision="2026-10-31", author="me")
    assert index["isUpdatable"] is True
    assert index["indexUrl"] == "https://github.com/owner/repo/releases/latest/download/Test_Dict.index.json"
    assert index["downloadUrl"] == "https://github.com/owner/repo/releases/latest/download/Test_Dict.zip"
    assert index["revision"] == "2026-10-31"
    assert index["author"] == "me"


def test_build_index_takes_revision_from_env(monkeypatch):
    monkeypatch.setenv("DALANG_DICT_REVISION", "2026-11-01")
    assert build_index("Test", "owner/repo", "Test_Dict")["revision"] == "2026-11-01"


def test_write_banks_splits_into_chunks(tmp_path):
    paths = write_banks({"kanji_meta_bank": [["一", "freq", i] for i in range(5)]}, tmp_path, chunk_size=2)
    assert [p.name for p in paths] == ["kanji_meta_bank_1.json", "kanji_meta_bank_2.json", "kanji_meta_bank_3.json"]
    assert json.loads(paths[-1].read_text(encoding="utf-8")) == [["一", "freq", 4]]


def test_validate_rejects_invalid_bank(tmp_path):
    (tmp_path / "index.json").write_text(json.dumps(build_index("Test", "owner/repo", "Test_Dict")))
    write_banks({"kanji_meta_bank": [["一", "not-freq", 1]]}, tmp_path)
    with pytest.raises(ValueError, match="kanji_meta_bank_1.json"):
        validate_dictionary_dir(tmp_path)


def test_package_dictionary_writes_zip_and_release_index(tmp_path):
    index = build_index("Test", "owner/repo", "Test_Dict")
    zip_path = package_dictionary(
        "Test_Dict", index, {"kanji_meta_bank": [["一", "freq", 1]]}, tmp_dir=tmp_path / "tmp", out_dir=tmp_path / "out"
    )
    with zipfile.ZipFile(zip_path) as zipf:
        assert sorted(zipf.namelist()) == ["index.json", "kanji_meta_bank_1.json"]
    assert json.loads((tmp_path / "out" / "Test_Dict.index.json").read_text(encoding="utf-8")) == index
    manifest = json.loads((tmp_path / "out" / "Test_Dict.manifest.json").read_text(encoding="utf-8"))
    assert manifest["entries"] == {"kanji_meta_bank": 1}
    assert manifest["sources"] == used_sources()


def _write(path, content: object = ""):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
    return path


def test_package_dictionary_validates_the_files_it_zips(tmp_path):
    index = build_index("Test", "owner/repo", "Test_Dict")
    manual = _write(tmp_path / "manual.pdf", "pdf")
    banks = {"kanji_meta_bank": [["一", "freq", 1]]}
    with pytest.raises(ValueError, match="dakanji-dictionary"):
        package_dictionary("Test_Dict", index, banks, extra_files={"manual.pdf": manual}, tmp_dir=tmp_path / "tmp")
    zip_path = package_dictionary(
        "Test_Dict",
        index,
        banks,
        extra_files={"manual.pdf": manual},
        format="dakanji-dictionary",
        tmp_dir=tmp_path / "tmp",
        out_dir=tmp_path / "out",
    )
    with zipfile.ZipFile(zip_path) as zipf:
        assert sorted(zipf.namelist()) == ["index.json", "kanji_meta_bank_1.json", "manual.pdf"]
    manifest = json.loads((tmp_path / "out" / "Test_Dict.manifest.json").read_text(encoding="utf-8"))
    assert manifest["format"] == "dakanji-dictionary"


def test_package_audio_dictionary(tmp_path):
    audio = _write(tmp_path / "猫【ねこ】.mp3", "audio")
    zip_path = package_dictionary(
        "Test_Audio",
        build_index("Test", "owner/repo", "Test_Audio"),
        {},
        extra_files={"audios/猫【ねこ】.mp3": audio},
        format="dakanji-audio",
        tmp_dir=tmp_path / "tmp",
        out_dir=tmp_path / "out",
    )
    with zipfile.ZipFile(zip_path) as zipf:
        assert zipf.namelist() == ["yomitan_index.json", "audios/猫【ねこ】.mp3"]
    manifest = json.loads((tmp_path / "out" / "Test_Audio.manifest.json").read_text(encoding="utf-8"))
    assert manifest["entries"] == {"audios": 1}
    index = json.loads((tmp_path / "out" / "Test_Audio.index.json").read_text(encoding="utf-8"))
    assert index["minimumDaLangVersion"] == "4.0"


def test_yomitan_dictionaries_get_no_minimum_dalang_version(tmp_path):
    package_dictionary("Test_Dict", INDEX, {"term_bank": TERM_BANK}, tmp_dir=tmp_path / "tmp", out_dir=tmp_path / "out")
    index = json.loads((tmp_path / "out" / "Test_Dict.index.json").read_text(encoding="utf-8"))
    assert "minimumDaLangVersion" not in index


def test_schema_version_is_the_newest_folder():
    from dalang_dict.validate import SCHEMA_DIR, SCHEMA_VERSION

    assert (SCHEMA_DIR.name, SCHEMA_VERSION) == ("v4", "4.0")


def test_package_examples_from_written_banks(tmp_path):
    bank = _write(tmp_path / "bank.json", [{"sentence": "猫だ。"}, {"sentence": "犬だ。"}])
    package_dictionary(
        "Test_Examples",
        build_index("Test", "owner/repo", "Test_Examples"),
        {"tag_bank": [["audio", "misc", 0, "Audio", 0]]},
        extra_files={"example_bank_1.json": bank},
        format="dakanji-examples",
        tmp_dir=tmp_path / "tmp",
        out_dir=tmp_path / "out",
    )
    manifest = json.loads((tmp_path / "out" / "Test_Examples.manifest.json").read_text(encoding="utf-8"))
    assert manifest["entries"] == {"example_bank": 2, "tag_bank": 1}


INDEX = build_index("Test", "owner/repo", "Test_Dict")
TERM_BANK = [["猫", "ねこ", "", "", 0, ["cat"], 1, ""]]
RADK = {"radicals": {"一": {"strokeCount": 1, "code": None, "kanji": ["一"]}}}
KRAD = {"kanji": {"一": ["一"]}}
AUDIO_LIST = {"audioSources": [{"name": "Forvo", "url": "https://example.com/{term}.mp3"}]}
KANJIVG = '<!-- kvg:element="x" --><g id="kvg:StrokePaths_04e00" kvg:element="一"></g>'

# format, files (archive name -> content), expected error or None
FORMAT_CASES = [
    ("yomitan", {"index.json": INDEX, "term_bank_1.json": TERM_BANK, "img/a.png": ""}, None),
    ("yomitan", {"index.json": INDEX, "example_bank_1.json": []}, "Unknown bank"),
    ("yomitan", {"index.json": INDEX, "term_bank_1.json": TERM_BANK, "audio_list.json": {}}, "DaKanji extensions"),
    (
        "dakanji-dictionary",
        {"index.json": INDEX, "term_bank_1.json": TERM_BANK, "manual.md": "", "audio_list.json": AUDIO_LIST},
        None,
    ),
    ("dakanji-examples", {"index.json": INDEX, "example_bank_1.json": [], "audios/a.opus": ""}, None),
    (
        "dakanji-examples",
        {"index.json": INDEX, "example_text_bank_1.txt": "", "example_text_meta_bank_1.json": {"tags": ["novel"]}},
        None,
    ),
    ("dakanji-examples", {"index.json": INDEX, "example_text_meta_bank_1.json": {}}, "has no text bank"),
    ("dakanji-examples", {"index.json": INDEX, "tag_bank_1.json": []}, "No example banks"),
    ("dakanji-examples", {"index.json": INDEX, "example_bank_1.json": [], "a.opus": ""}, "Unexpected files"),
    ("dakanji-examples", {"index.json": INDEX, "example_bank_1.json": [], "term_bank_1.json": []}, "Unknown bank"),
    ("dakanji-audio", {"yomitan_index.json": INDEX, "audios/猫【ねこ】(1).mp3": ""}, None),
    ("dakanji-audio", {"yomitan_index.json": INDEX, "entries.json": [], "audios/1.opus": ""}, None),
    ("dakanji-audio", {"yomitan_index.json": INDEX, "猫.mp3": ""}, "No audio files"),
    ("dakanji-audio", {"yomitan_index.json": INDEX, "audios/猫.mp3": "", "manual.pdf": ""}, "Unexpected files"),
    ("dakanji-audio", {"index.json": INDEX, "audios/猫.mp3": ""}, "yomitan_index.json"),
    ("dakanji-radicals", {"index.json": INDEX, "radkfile.json": RADK, "kradfile.json": KRAD}, None),
    ("dakanji-radicals", {"index.json": INDEX, "radkfile.json": RADK}, "exactly one"),
    (
        "dakanji-radicals",
        {"index.json": INDEX, "radkfile.json": {"radicals": {"一": {}}}, "kradfile.json": KRAD},
        "strokeCount",
    ),
    (
        "dakanji-radicals",
        {"index.json": INDEX, "radkfile.json": RADK, "kradfile.json": {"kanji": {"一": "一"}}},
        "is not of type 'array'",
    ),
    (
        "dakanji-radicals",
        {"index.json": INDEX, "radkfile.json": RADK, "kradfile.json": KRAD, "a.txt": ""},
        "Unexpected files",
    ),
    ("dakanji-stroke-order", {"index.json": INDEX, "04e00.svg": KANJIVG}, None),
    ("dakanji-stroke-order", {"index.json": INDEX, "04e00.svg": '<!-- kvg:element="一" -->'}, "no kvg:element"),
    ("dakanji-stroke-order", {"index.json": INDEX, "kanji/04e00.svg": KANJIVG}, "zip root"),
    ("dakanji-stroke-order", {"index.json": INDEX}, "No SVG files"),
    # DaKanji's own schemas
    (
        "dakanji-dictionary",
        {"index.json": INDEX, "audio_list.json": {"audioSources": [{"url": "x"}]}},
        "'name' is a required",
    ),
    (
        "dakanji-examples",
        {"index.json": INDEX, "example_bank_1.json": [{"tags": ["slang"]}]},
        "'sentence' is a required",
    ),
    ("dakanji-audio", {"yomitan_index.json": INDEX, "index.json": {"files": {}}, "audios/1.opus": ""}, "'headwords'"),
    ("yomitan", {"index.json": {**INDEX, "exampleTokenization": "auto"}, "term_bank_1.json": TERM_BANK}, "'manual'"),
]


@pytest.mark.parametrize(("format", "files", "error"), FORMAT_CASES)
def test_validate_format(tmp_path, format, files, error):
    for name, content in files.items():
        _write(tmp_path / name, content)
    if error is None:
        validate_dictionary_dir(tmp_path, format)
    else:
        with pytest.raises((ValueError, FileNotFoundError), match=error):
            validate_dictionary_dir(tmp_path, format)


def test_package_radicals_counts_radicals_and_kanji(tmp_path):
    package_dictionary(
        "Test_Radicals",
        INDEX,
        {},
        extra_files={
            "radkfile.json": _write(tmp_path / "r.json", RADK),
            "kradfile.json": _write(tmp_path / "k.json", KRAD),
        },
        format="dakanji-radicals",
        tmp_dir=tmp_path / "tmp",
        out_dir=tmp_path / "out",
    )
    manifest = json.loads((tmp_path / "out" / "Test_Radicals.manifest.json").read_text(encoding="utf-8"))
    assert manifest["entries"] == {"kanji": 1, "radicals": 1}


def _rule(type: str, **fields) -> dict:
    return {"type": type, "conditionsIn": ["v"], "conditionsOut": ["v"], **fields}


def _transforms(*rules: dict) -> dict:
    return {
        "language": "ja",
        "conditions": {"v": {"name": "Verb", "isDictionaryForm": True}},
        "transforms": {"past": {"name": "past", "rules": list(rules)}},
    }


SUFFIX_RULE = _rule("suffix", inflected="た", base="る")
TRANSFORMS = _transforms(SUFFIX_RULE, _rule("other", isInflected={}))

# files (archive name -> content), expected error or None
DEINFLECTION_CASES = [
    ({"index.json": INDEX, "japanese-transforms.json": TRANSFORMS}, None),
    (
        {"index.json": INDEX, "japanese-transforms.json": TRANSFORMS, "korean-transforms.json": TRANSFORMS},
        "exactly one",
    ),
    ({"index.json": INDEX}, "exactly one"),
    ({"index.json": INDEX, "japanese.json": _transforms(SUFFIX_RULE)}, "-transforms.json"),
    ({"index.json": INDEX, "japanese-transforms.json": TRANSFORMS, "readme.txt": ""}, "exactly one"),
    ({"index.json": INDEX, "rules/japanese-transforms.json": TRANSFORMS}, "zip root"),
    (
        {"index.json": INDEX, "japanese-transforms.json": {"language": "ja", "conditions": {}}},
        "'transforms' is a required property",
    ),
    ({"index.json": INDEX, "japanese-transforms.json": _transforms(_rule("regex"))}, "'regex' is not one of"),
    (
        {"index.json": INDEX, "japanese-transforms.json": _transforms(_rule("prefix", isInflected={}))},
        "'inflected' is a required property",
    ),
    (
        {
            "index.json": INDEX,
            "japanese-transforms.json": _transforms(_rule("suffix", inflected="た", base="る", conditionsIn=["x"])),
        },
        "unknown conditions",
    ),
]


@pytest.mark.parametrize(("files", "error"), DEINFLECTION_CASES)
def test_validate_deinflection_rules(tmp_path, files, error):
    for name, content in files.items():
        _write(tmp_path / name, content)
    if error is None:
        validate_dictionary_dir(tmp_path, "dakanji-deinflection-rules")
    else:
        with pytest.raises(ValueError, match=error):
            validate_dictionary_dir(tmp_path, "dakanji-deinflection-rules")


def test_package_deinflection_rules_sets_the_minimum_version_and_counts_rules(tmp_path):
    zip_path = package_dictionary(
        "japanese-transforms",
        build_index("Rules", "owner/repo", "japanese-transforms"),
        {},
        extra_files={"japanese-transforms.json": _write(tmp_path / "rules.json", TRANSFORMS)},
        sources={},
        format="dakanji-deinflection-rules",
        tmp_dir=tmp_path / "tmp",
        out_dir=tmp_path / "out",
    )
    with zipfile.ZipFile(zip_path) as zipf:
        assert sorted(zipf.namelist()) == ["index.json", "japanese-transforms.json"]
    out = tmp_path / "out"
    assert (
        json.loads((out / "japanese-transforms.index.json").read_text(encoding="utf-8"))["minimumDaLangVersion"]
        == "4.0"
    )
    manifest = json.loads((out / "japanese-transforms.manifest.json").read_text(encoding="utf-8"))
    assert (manifest["format"], manifest["entries"]) == ("dakanji-deinflection-rules", {"rules": 2})


def test_validate_rejects_unknown_format(tmp_path):
    with pytest.raises(ValueError, match="Unknown format"):
        validate_dictionary_dir(tmp_path, "dadb")


def _package(tmp_path, revision, entries):
    index = build_index("Test", "owner/repo", "Test_Dict", revision=revision)
    package_dictionary(
        "Test_Dict", index, {"kanji_meta_bank": entries}, tmp_dir=tmp_path / "tmp", out_dir=tmp_path / "out"
    )
    return json.loads((tmp_path / "out" / "Test_Dict.manifest.json").read_text(encoding="utf-8"))


def test_manifest_hash_ignores_revision_but_not_content(tmp_path):
    first = _package(tmp_path, "2026-10-01", [["一", "freq", 1]])
    assert _package(tmp_path, "2026-10-31", [["一", "freq", 1]])["contentSha256"] == first["contentSha256"]
    assert _package(tmp_path, "2026-10-31", [["一", "freq", 2]])["contentSha256"] != first["contentSha256"]


def _url_source(tmp_path, content):
    source_file = tmp_path / "source.txt"
    source_file.write_text(content)
    return Url("source.txt", source_file.as_uri())


def test_fetch_locks_new_source_and_verifies_it(tmp_path):
    lock_file, cache = tmp_path / "sources.lock.json", tmp_path / "cache"
    source = _url_source(tmp_path, "data")

    path = fetch(source, cache_dir=cache, lock_file=lock_file)
    assert path.read_text() == "data"
    assert load_lock(lock_file)["source.txt"]["sha256"] == hashlib.sha256(b"data").hexdigest()

    _url_source(tmp_path, "changed upstream")
    path.unlink()  # forces a download of the changed source
    with pytest.raises(ValueError, match="update-sources"):
        fetch(source, cache_dir=cache, lock_file=lock_file)


def test_fetch_records_versions_and_use(tmp_path):
    lock_file, cache = tmp_path / "sources.lock.json", tmp_path / "cache"
    source = Url("source.txt", _url_source(tmp_path, "data").address, used_for="everything")
    fetch(source, cache_dir=cache, lock_file=lock_file)
    vendored = Vendored("frozen", str(tmp_path / "frozen.txt"), version="2020-01-01", used_for="old data")
    assert fetch(vendored) == tmp_path / "frozen.txt"

    today = datetime.date.today().isoformat()
    assert used_sources()["source.txt"] == {"version": today, "usedFor": "everything"}
    assert used_sources()["frozen"] == {"version": "2020-01-01", "usedFor": "old data"}
    assert "used_for" not in load_lock(lock_file)["source.txt"]

    # Changing the description does not relock the source
    fetch(Url("source.txt", source.address, used_for="other"), cache_dir=cache, lock_file=lock_file)
    assert load_lock(lock_file)["source.txt"]["version"] == today


def test_update_sources_updates_changed_url_source(tmp_path):
    lock_file, cache = tmp_path / "sources.lock.json", tmp_path / "cache"
    fetch(_url_source(tmp_path, "data"), cache_dir=cache, lock_file=lock_file)

    assert update_sources(cache_dir=cache, lock_file=lock_file) == []
    _url_source(tmp_path, "new data")
    assert update_sources(cache_dir=cache, lock_file=lock_file) == ["source.txt"]
    assert fetch(_url_source(tmp_path, "new data"), cache_dir=cache, lock_file=lock_file).read_text() == "new data"


def test_github_file_is_locked_to_latest_commit(tmp_path, monkeypatch):
    lock_file, cache = tmp_path / "sources.lock.json", tmp_path / "cache"
    for commit in ("c1", "c2"):
        (tmp_path / commit).write_text(f"data {commit}")
    latest = {"commit": "c1"}
    monkeypatch.setattr(GitHubFile, "latest_version", lambda self: latest["commit"])
    monkeypatch.setattr(GitHubFile, "url", lambda self, version: (tmp_path / version).as_uri())
    source = GitHubFile("data.txt", "owner/repo", "data.txt")

    assert fetch(source, cache_dir=cache, lock_file=lock_file).read_text() == "data c1"
    latest["commit"] = "c2"
    assert fetch(source, cache_dir=cache, lock_file=lock_file).read_text() == "data c1"  # stays locked
    assert update_sources(cache_dir=cache, lock_file=lock_file) == ["data.txt"]
    assert load_lock(lock_file)["data.txt"]["version"] == "c2"


def test_github_release_asset_is_locked_to_latest_release(tmp_path, monkeypatch):
    lock_file, cache = tmp_path / "sources.lock.json", tmp_path / "cache"
    for tag in ("v1", "v2"):
        (tmp_path / tag).write_text(f"model {tag}")
    latest = {"tag": "v1"}
    monkeypatch.setattr(GitHubReleaseAsset, "latest_version", lambda self: latest["tag"])
    monkeypatch.setattr(GitHubReleaseAsset, "url", lambda self, version: (tmp_path / version).as_uri())
    source = GitHubReleaseAsset("model.zip", "owner/repo", "model.zip", used_for="weights")

    assert fetch(source, cache_dir=cache, lock_file=lock_file).read_text() == "model v1"
    assert used_sources()["model.zip"]["version"] == "v1"
    latest["tag"] = "v2"
    assert update_sources(cache_dir=cache, lock_file=lock_file) == ["model.zip"]
    assert fetch(source, cache_dir=cache, lock_file=lock_file).read_text() == "model v2"


def test_github_release_asset_url():
    asset = GitHubReleaseAsset("model.zip", "owner/repo", "weights.zip")
    assert asset.url("v2.0") == "https://github.com/owner/repo/releases/download/v2.0/weights.zip"


def test_github_release_asset_pattern_matches_one_asset(monkeypatch):
    release = {"assets": [{"name": "radkfile-3.6.2+1.json.zip"}, {"name": "radkfile-3.6.2+1.json.tgz"}]}
    monkeypatch.setattr(sources, "_github_api", lambda path: release)
    asset = GitHubReleaseAsset("radkfile.json.zip", "owner/repo", "radkfile-*.json.zip")
    assert asset.url("3.6.2+1") == "https://github.com/owner/repo/releases/download/3.6.2+1/radkfile-3.6.2+1.json.zip"
    with pytest.raises(ValueError, match="not one asset"):
        GitHubReleaseAsset("radk", "owner/repo", "radkfile-*").url("3.6.2+1")


def test_github_repo_is_locked_to_newest_commit_of_its_paths(monkeypatch):
    commits = {
        "ext/js/language": {"sha": "old", "commit": {"committer": {"date": "2026-11-01T00:00:00Z"}}},
        "test/language": {"sha": "new", "commit": {"committer": {"date": "2026-11-20T00:00:00Z"}}},
    }
    calls = []

    def api(path):
        calls.append(path)
        return [commits[path.split("&path=")[1].split("&")[0]]]

    monkeypatch.setattr(sources, "_github_api", api)
    repo = GitHubRepo("yomitan.tar.gz", "yomidevs/yomitan", path="ext/js/language test/language")
    assert repo.latest_version() == "new"
    assert calls[0] == "repos/yomidevs/yomitan/commits?sha=main&path=ext/js/language&per_page=1"
    assert repo.url("new") == "https://codeload.github.com/yomidevs/yomitan/tar.gz/new"


def test_manifest_changed():
    old = {"contentSha256": "a", "entries": {"kanji_meta_bank": 100}}
    assert manifest_changed({"contentSha256": "a", "entries": {"kanji_meta_bank": 100}}, old) is False
    assert manifest_changed({"contentSha256": "b", "entries": {"kanji_meta_bank": 98}}, old) is True
    assert manifest_changed({"contentSha256": "b", "entries": {}}, None) is True
    with pytest.raises(ValueError, match="dropped"):
        manifest_changed({"contentSha256": "b", "entries": {"kanji_meta_bank": 90}}, old)


def test_release_changed_compares_with_previous_release(tmp_path):
    out, previous = tmp_path / "out", tmp_path / "previous"
    out.mkdir()
    previous.mkdir()
    manifest = {"contentSha256": "a", "entries": {"kanji_meta_bank": 1}}
    (out / "Test_Dict.manifest.json").write_text(json.dumps(manifest))
    assert release_changed(out, previous) == ["Test_Dict"]  # never released
    (previous / "Test_Dict.manifest.json").write_text(json.dumps(manifest))
    assert release_changed(out, previous) == []


def test_release_notes_list_sources_and_changes(tmp_path):
    out, previous = tmp_path / "out", tmp_path / "previous"
    out.mkdir()
    previous.mkdir()
    commit = "a" * 40
    new = {
        "revision": "2026-11-02",
        "contentSha256": "b",
        "entries": {"kanji_meta_bank": 3},
        "sources": {"data.json": {"version": "b" * 40, "usedFor": "levels"}},
    }
    (out / "Test_Dict.manifest.json").write_text(json.dumps(new))
    assert "First release." in release_notes(out, previous)

    old = {**new, "revision": "2026-11-01", "contentSha256": "a", "entries": {"kanji_meta_bank": 2}}
    old["sources"] = {"data.json": {"version": commit, "usedFor": "levels"}}
    (previous / "Test_Dict.manifest.json").write_text(json.dumps(old))
    notes = release_notes(out, previous)
    assert "- `data.json` @ `bbbbbbb`: levels" in notes
    assert "Changes since 2026-11-01" in notes
    assert "- `data.json`: `aaaaaaa` → `bbbbbbb`" in notes
    assert "- `kanji_meta_bank`: 2 → 3 entries" in notes

    del old["sources"]  # released before source tracking
    (previous / "Test_Dict.manifest.json").write_text(json.dumps(old))
    assert "data.json`:" not in release_notes(out, previous)


class _FlakyHandler(http.server.BaseHTTPRequestHandler):
    """Serves CONTENT, cutting the first response off halfway, and honours `Range` like Tatoeba's CDN."""

    CONTENT = bytes(range(256)) * 1000
    requests: list[str | None] = []

    def do_GET(self):
        self.requests.append(self.headers.get("Range"))
        start = int(self.headers["Range"].removeprefix("bytes=").removesuffix("-")) if self.headers["Range"] else 0
        self.send_response(206 if start else 200)
        self.send_header("Content-Length", str(len(self.CONTENT) - start))
        self.end_headers()
        body = self.CONTENT[start:]
        self.wfile.write(body[: len(body) // 2] if len(self.requests) == 1 else body)

    def log_message(self, format, *args):
        pass


def test_download_resumes_cut_off_download(tmp_path, monkeypatch):
    monkeypatch.setattr(sources.time, "sleep", lambda seconds: None)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _FlakyHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        sources._download(f"http://127.0.0.1:{server.server_port}/file", tmp_path / "file")
    finally:
        server.shutdown()
    assert (tmp_path / "file").read_bytes() == _FlakyHandler.CONTENT
    assert _FlakyHandler.requests == [None, f"bytes={len(_FlakyHandler.CONTENT) // 2}-"]


class _TeapotHandler(http.server.BaseHTTPRequestHandler):
    agents: list = []

    def do_GET(self):
        self.agents.append(self.headers["User-Agent"])
        self.send_error(418)

    def log_message(self, format, *args):
        pass


def test_download_fails_on_client_error_without_retrying(tmp_path, monkeypatch):
    monkeypatch.setattr(sources.time, "sleep", lambda seconds: None)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _TeapotHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with pytest.raises(urllib.error.HTTPError, match="418"):
            sources._download(f"http://127.0.0.1:{server.server_port}/file", tmp_path / "file")
    finally:
        server.shutdown()
    assert _TeapotHandler.agents == [sources.USER_AGENT]
