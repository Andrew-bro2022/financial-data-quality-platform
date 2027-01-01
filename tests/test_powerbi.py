"""Check portable report definitions and curated data without starting Desktop."""

import csv
import json
from pathlib import Path
from zipfile import ZipFile

from financial_dq import ROOT
from scripts import build_powerbi as project

DASHBOARD = ROOT / "powerbi" / "dashboard"
REPORT = DASHBOARD / project.REPORT / "definition"


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_project_regeneration(tmp_path):
    project.generate(tmp_path)
    generated = {p.relative_to(tmp_path) for p in tmp_path.rglob("*") if p.is_file()}
    actual = {
        p.relative_to(DASHBOARD)
        for p in DASHBOARD.rglob("*")
        if p.is_file() and ".pbi" not in p.parts and p.suffix != ".pbix"
    }
    assert generated == actual
    for file in generated:
        assert load(tmp_path / file) == load(DASHBOARD / file), file


def test_both_export_sets_follow_the_audit_summaries():
    for revision, directory in (("fail", "power_bi"), ("pass", "power_bi_repaired")):
        summary = load(ROOT / "examples" / revision / "summary.json")
        expected = {
            "bi_batch": 1,
            "bi_controls": len(summary["controls"]),
            "bi_transactions": summary["compared_keys"],
            "bi_findings": sum(summary["rule_hits"].values()),
        }
        for stem, n in expected.items():
            path = ROOT / "examples" / directory / f"{stem}.csv"
            with path.open(encoding="utf-8", newline="") as stream:
                rows = list(csv.DictReader(stream))
            assert len(rows) == n
            assert all(row["batch_id"] == summary["identity"] for row in rows)
            if stem == "bi_batch":
                assert rows[0]["batch_status"] == revision.upper()
                assert int(rows[0]["exception_keys"]) == summary["exception_keys"]


def test_model_and_visual_references():
    model = load(DASHBOARD / project.MODEL / "model.bim")["model"]
    tables = {t["name"]: t for t in model["tables"]}
    assert set(tables) == set(project.TABLES)
    assert {r["fromTable"] for r in model["relationships"]} == set(tables) - {"Revisions"}
    for relation in model["relationships"]:
        assert relation["toTable"] == "Revisions"
        assert relation["toColumn"] == relation["fromColumn"] == "batch_id"
        assert relation["crossFilteringBehavior"] == "oneDirection"
    for table in tables.values():
        expression = "\n".join(table["partitions"][0]["source"]["expression"])
        assert expression.startswith("#table(type table")
        assert "File.Contents" not in expression and "Web.Contents" not in expression
    pages = REPORT / "pages"
    order = load(pages / "pages.json")["pageOrder"]
    assert len(set(order)) == 3
    for name in order:
        page = load(pages / name / "page.json")
        visuals = list((pages / name).glob("visuals/*/visual.json"))
        assert len(visuals) >= 4
        for file in visuals:
            item = load(file)
            pos = item["position"]
            assert 0 <= pos["x"] < pos["x"] + pos["width"] <= page["width"]
            assert 0 <= pos["y"] < pos["y"] + pos["height"] <= page["height"]
            for role in item["visual"].get("query", {}).get("queryState", {}).values():
                for projection in role["projections"]:
                    ((kind, ref),) = projection["field"].items()
                    entity = ref["Expression"]["SourceRef"]["Entity"]
                    fields = tables[entity][kind.lower() + "s"]
                    assert ref["Property"] in {f["name"] for f in fields}


def test_desktop_bundle_matches_report_layout():
    with ZipFile(DASHBOARD / f"{project.NAME}.pbix") as pbix:
        assert pbix.testzip() is None
        assert pbix.getinfo("DataModel").file_size > 0
        for file in REPORT.rglob("visual.json"):
            embedded = json.loads(
                pbix.read("Report/definition/" + file.relative_to(REPORT).as_posix())
            )
            expected = load(file)
            assert embedded["name"] == expected["name"]
            assert embedded["visual"]["visualType"] == expected["visual"]["visualType"]
