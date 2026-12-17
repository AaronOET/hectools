import pytest

from hectools import __version__, cli


@pytest.mark.parametrize("flag", ["-v", "--version"])
def test_version(flag, capsys):
    with pytest.raises(SystemExit) as exit_:
        cli.main([flag])
    assert exit_.value.code == 0
    assert capsys.readouterr().out.strip() == f"hectools {__version__}"


@pytest.mark.parametrize("argv", [["-h"], []])
def test_help_lists_tools(argv, capsys):
    try:
        cli.main(argv)
    except SystemExit as exit_:
        assert exit_.code == 0
    assert "clrras" in capsys.readouterr().out


def test_tool_help(capsys):
    with pytest.raises(SystemExit) as exit_:
        cli.main(["clrras", "-h"])
    assert exit_.value.code == 0
    out = capsys.readouterr().out
    assert out.startswith("usage: clrras") and "--input-hdf" in out


def test_runs_tool(tmp_path, capsys):
    assert cli.main(["clrras", str(tmp_path / "missing.prj")]) == 1
    assert "Not found" in capsys.readouterr().err


def test_unknown_tool(capsys):
    with pytest.raises(SystemExit) as exit_:
        cli.main(["nosuch"])
    assert exit_.value.code == 2
    assert "unknown tool 'nosuch'" in capsys.readouterr().err
