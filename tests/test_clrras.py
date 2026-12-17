from pathlib import Path

import pytest

from hectools import clrras


def make_project(folder: Path):
    (folder / "Model.prj").write_text(
        "Proj Title=Model\nGeom File=g01\nPlan File=p01\nPlan File=p02\nUnsteady File=u01\n")
    (folder / "Model.g01").write_text("Geom Title=G\n")
    (folder / "Model.u01").write_text("Flow Title=U\n")
    (folder / "Model.p01").write_text("Plan Title=A\nShort Identifier=RunA\n")
    (folder / "Model.p02").write_text("Plan Title=B\nShort Identifier=RunB\n")
    for name in ["Model.p01.hdf", "Model.p02.hdf", "Model.O01", "Model.x01",
                 "Model.g01.hdf", "Model.dss", "Model.p01.01JAN2000 2400.rst"]:
        (folder / name).write_bytes(b"x")
    (folder / "RunA").mkdir()
    (folder / "RunA" / "PostProcessing.hdf").write_bytes(b"x")
    (folder / "RunA" / "Depth.tif").write_bytes(b"x")
    return folder / "Model.prj"


def names(paths):
    return sorted(p.name for p in paths)


def test_find_project(tmp_path):
    prj = make_project(tmp_path)
    (tmp_path / "shape.prj").write_text('GEOGCS["WGS 84"]')
    assert clrras.find_project(tmp_path) == prj.resolve()
    with pytest.raises(clrras.ClrRasError):
        clrras.find_project(tmp_path / "shape.prj")


def test_collect_whole_project(tmp_path):
    prj = make_project(tmp_path)
    c = clrras.collect(prj)
    assert names(c.files) == ["Depth.tif", "Model.O01", "Model.dss", "Model.p01.hdf",
                              "Model.p02.hdf", "Model.x01", "PostProcessing.hdf"]
    kept = dict((p.name, why) for p, why in c.kept)
    assert kept["Model.g01.hdf"] == "needs --input-hdf"
    assert kept["Model.p01.01JAN2000 2400.rst"] == "needs --restart"


def test_collect_one_plan_keeps_shared(tmp_path):
    prj = make_project(tmp_path)
    c = clrras.collect(prj, plans=["P02"])
    assert names(c.files) == ["Model.p02.hdf"]
    kept = dict((p.name, why) for p, why in c.kept)
    assert kept["Model.x01"] == "shared with other plans"


def test_unknown_plan(tmp_path):
    with pytest.raises(clrras.ClrRasError):
        clrras.collect(make_project(tmp_path), plans=["p09"])


def test_named_in_input_is_kept(tmp_path):
    prj = make_project(tmp_path)
    (tmp_path / "Model.u01").write_text("Flow Title=U\nRestart Filename=Model.p01.01JAN2000 2400.rst\n")
    c = clrras.collect(prj, restart=True)
    assert ("Model.p01.01JAN2000 2400.rst", "named in an input file") in [(p.name, w) for p, w in c.kept]


def test_main_delete(tmp_path, capsys):
    prj = make_project(tmp_path)
    assert clrras.main([str(prj), "--delete", "--yes"]) == 0
    assert not (tmp_path / "Model.p01.hdf").exists()
    assert not (tmp_path / "RunA").exists()
    assert (tmp_path / "Model.g01.hdf").exists()
    assert (tmp_path / "Model.p01").exists()
    assert "Deleted 7 files." in capsys.readouterr().out


def test_main_preview_deletes_nothing(tmp_path):
    prj = make_project(tmp_path)
    assert clrras.main([str(prj)]) == 0
    assert (tmp_path / "Model.p01.hdf").exists()
