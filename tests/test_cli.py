"""
Unit tests for cli.py's pure-logic helpers (argument parsing, path
collection/dedup). These don't launch a browser or touch the network.
"""

from akhara_ocr.cli import build_arg_parser, collect_image_paths


def test_parser_defaults():
    parser = build_arg_parser()
    args = parser.parse_args(["photo.jpg"])
    assert args.images == ["photo.jpg"]
    assert args.headed is False
    assert args.no_save is False
    assert args.slow_mo == 0


def test_parser_flags():
    parser = build_arg_parser()
    args = parser.parse_args(
        ["a.jpg", "b.png", "--headed", "--slow-mo", "300", "--timeout", "5000", "-v"]
    )
    assert args.images == ["a.jpg", "b.png"]
    assert args.headed is True
    assert args.slow_mo == 300
    assert args.timeout == 5000
    assert args.verbose is True


def test_collect_image_paths_dedupes_and_preserves_order(tmp_path):
    f1 = tmp_path / "a.jpg"
    f2 = tmp_path / "b.jpg"
    f1.write_bytes(b"x")
    f2.write_bytes(b"x")

    parser = build_arg_parser()
    args = parser.parse_args([str(f1), str(f2), str(f1)])  # f1 duplicated

    paths = collect_image_paths(args)
    assert paths == [f1, f2]


def test_collect_image_paths_skips_missing_files(tmp_path):
    exists = tmp_path / "real.jpg"
    exists.write_bytes(b"x")
    missing = tmp_path / "missing.jpg"

    parser = build_arg_parser()
    args = parser.parse_args([str(exists), str(missing)])

    paths = collect_image_paths(args)
    assert paths == [exists]


def test_collect_image_paths_with_glob(tmp_path):
    (tmp_path / "one.jpg").write_bytes(b"x")
    (tmp_path / "two.jpg").write_bytes(b"x")
    (tmp_path / "note.txt").write_bytes(b"x")

    parser = build_arg_parser()
    args = parser.parse_args(["--glob", str(tmp_path / "*.jpg")])

    paths = collect_image_paths(args)
    assert {p.name for p in paths} == {"one.jpg", "two.jpg"}
