from videoconverter import cli


def test_expand_inputs_globs_and_keeps_plain_names(tmp_path):
    (tmp_path / "a.mov").write_bytes(b"")
    (tmp_path / "b.mov").write_bytes(b"")
    paths = cli.expand_inputs([str(tmp_path / "*.mov"), "plain.mov"])
    assert [p.name for p in paths] == ["a.mov", "b.mov", "plain.mov"]


def test_parser_defaults():
    args = cli.build_parser().parse_args(["a.mov"])
    assert args.quality == "balanced" and not args.reencode and not args.force
