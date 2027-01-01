"""Build the portable two-revision Power BI Desktop project from curated dbt exports."""

import csv
import json
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "powerbi" / "dashboard"
NAME = "Daily Controls"
SCHEMAS = "https://developer.microsoft.com/json-schemas/fabric/"
DEFINITION = "item/report/definition/"
REPORT = f"{NAME}.Report"
MODEL = f"{NAME}.SemanticModel"
TABLES = {
    "Revisions": "bi_batch",
    "Controls": "bi_controls",
    "Comparison": "bi_transactions",
    "Evidence": "bi_findings",
}
INTEGERS = {
    "matched_keys",
    "exception_keys",
    "compared_keys",
    "mismatched_keys",
    "unkeyed_rows",
    "raw_rows",
    "comparable_rows",
    "quarantined_rows",
    "unsummable_rows",
    "source_row",
    "target_row",
    "raw_minor",
    "quarantined_minor",
    "comparable_minor",
}
MEASURES = {
    "Exact matches": ("Revisions", "SUM('Revisions'[matched_keys])"),
    "Exception keys": ("Revisions", "SUM('Revisions'[exception_keys])"),
    "Unkeyed rows": ("Revisions", "SUM('Revisions'[unkeyed_rows])"),
    "Rule hits": ("Evidence", "COALESCE(COUNTROWS('Evidence'), 0)"),
    "Quarantined rows": ("Controls", "SUM('Controls'[quarantined_rows])"),
}


def amount(name: str, side: str) -> str:
    return f"COALESCE(CALCULATE(SUM('Controls'[{name}_minor]), 'Controls'[side] = \"{side}\"), 0)"


for population in ("raw", "comparable", "quarantined"):
    for label, calc in [
        ("source", amount(population, "source")),
        ("target", amount(population, "target")),
        ("delta", f"{amount(population, 'target')} - {amount(population, 'source')}"),
    ]:
        MEASURES[f"{population.title()} {label}"] = (
            "Controls",
            "IF(HASONEVALUE('Revisions'[batch_id]) && "
            "NOT ISBLANK(SELECTEDVALUE('Controls'[currency])), "
            f"DIVIDE({calc}, 100))",
        )


def write(root: Path, file: str, data: dict, schema: str = "") -> None:
    if schema:
        data = {"$schema": f"{SCHEMAS}{schema}/schema.json", **data}
    path = root / file
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )


def m_string(text: str) -> str:
    return (
        '"'
        + text.replace("#", "#(0023)")
        .replace('"', '""')
        .replace("\r", "#(cr)")
        .replace("\n", "#(lf)")
        + '"'
    )


def table(name: str, stem: str) -> dict:
    rows = []
    fields = None
    for revision, folder in [("01  Original", "power_bi"), ("02  Repaired", "power_bi_repaired")]:
        path = ROOT / "examples" / folder / f"{stem}.csv"
        with path.open(encoding="utf-8", newline="") as f:
            reader = csv.reader(f, strict=True)
            header = next(reader)
            if fields and header != fields:
                raise ValueError(f"Revision schema changed for {name}")
            fields = header
            for row in reader:
                if len(row) != len(header):
                    raise ValueError(f"Invalid record in {name}")
                if name == "Revisions":
                    row.append(revision)
                rows.append(row)
    if name == "Revisions":
        fields.append("Revision")
    columns, types = [], []
    for field in fields:
        numeric = field in INTEGERS
        columns.append(
            {
                "name": field,
                "dataType": "int64" if numeric else "string",
                "sourceColumn": field,
                "summarizeBy": "none",
                "isHidden": field == "batch_id",
            }
        )
        types.append(f"{field} = " + ("nullable number" if numeric else "nullable text"))

    def cell(field: str, value: str) -> str:
        if not value:
            return "null"
        if field in INTEGERS:
            number = int(value)
            if abs(number) >= 2**53:
                raise ValueError("This embedded sample requires exact integer values")
            return str(number)
        return m_string(value)

    query = ["#table(type table [" + ", ".join(types) + "], {"]
    for i, row in enumerate(rows):
        items = [cell(k, v) for k, v in zip(fields, row, strict=True)]
        query.append("    {" + ", ".join(items) + "}" + ("," if i + 1 < len(rows) else ""))
    query.append("})")
    measures = [
        {
            "name": label,
            "expression": expr,
            "formatString": "#,0.00;(#,0.00);0.00" if "DIVIDE(" in expr else "#,0",
        }
        for label, (owner, expr) in MEASURES.items()
        if owner == name
    ]
    return {
        "name": name,
        "columns": columns,
        "measures": measures,
        "partitions": [
            {"name": name, "mode": "import", "source": {"type": "m", "expression": query}}
        ],
    }


def semantic(root: Path) -> None:
    write(
        root,
        MODEL + "/definition.pbism",
        {"version": "1.0", "settings": {}},
        "item/semanticModel/definitionProperties/1.0.0",
    )
    relationships = [
        {
            "name": str(uuid.uuid5(uuid.NAMESPACE_URL, "financial-dq/" + name)),
            "fromTable": name,
            "fromColumn": "batch_id",
            "toTable": "Revisions",
            "toColumn": "batch_id",
            "crossFilteringBehavior": "oneDirection",
        }
        for name in TABLES
        if name != "Revisions"
    ]
    write(
        root,
        MODEL + "/model.bim",
        {
            "name": NAME,
            "compatibilityLevel": 1600,
            "model": {
                "culture": "en-US",
                "defaultPowerBIDataSourceVersion": "powerBI_V3",
                "sourceQueryCulture": "en-CA",
                "tables": [table(k, v) for k, v in TABLES.items()],
                "relationships": relationships,
            },
        },
    )


def literal(value):
    text = (
        str(value).lower()
        if isinstance(value, bool)
        else (str(value) + "D" if isinstance(value, int) else "'" + value.replace("'", "''") + "'")
    )
    return {"expr": {"Literal": {"Value": text}}}


def colour(hexcode):
    return {"solid": {"color": literal(hexcode)}}


def props(**data):
    return [{"properties": data}]


def projection(field):
    if field in MEASURES:
        entity, kind, prop, label = MEASURES[field][0], "Measure", field, field
    else:
        entity, prop = field.split(".")
        kind, label = "Column", prop.replace("_", " ").capitalize()
    return {
        "field": {kind: {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}},
        "queryRef": entity + "." + prop,
        "displayName": label,
    }


def heading(text, subtitle):
    lines = []
    for line, size, color in [(text, "22pt", "#143F3A"), (subtitle, "11pt", "#476663")]:
        lines.append(
            {
                "textRuns": [
                    {
                        "value": line,
                        "textStyle": {
                            "fontFamily": "Segoe UI",
                            "fontSize": size,
                            "color": color,
                            "fontWeight": "bold" if size == "22pt" else "normal",
                        },
                    }
                ]
            }
        )
    return {
        "visualType": "textbox",
        "objects": {"general": props(paragraphs=lines)},
        "visualContainerObjects": {"background": props(show=literal(False))},
    }


def chart(kind, title, **roles):
    fields = {k: {"projections": [projection(v) for v in values]} for k, values in roles.items()}
    config = {
        "visualType": kind,
        "query": {"queryState": fields},
        "visualContainerObjects": {
            "title": props(
                show=literal(True),
                text=literal(title),
                fontColor=colour("#143F3A"),
                fontSize=literal(13),
                bold=literal(True),
            ),
            "background": props(
                show=literal(True), color=colour("#FFFFFF"), transparency=literal(0)
            ),
        },
        "drillFilterOtherVisuals": True,
    }
    if kind == "tableEx":
        config["objects"] = {
            "total": props(totals=literal(False)),
            "columnHeaders": props(
                backColor=colour("#DDECE7"), fontColor=colour("#143F3A"), fontSize=literal(10)
            ),
            "values": props(fontSize=literal(10)),
            "grid": props(rowPadding=literal(5)),
        }
    elif kind == "clusteredBarChart":
        config["objects"] = {
            "dataPoint": props(defaultColor=colour("#007C70")),
            "labels": props(show=literal(True)),
        }
    return config


def grid(title, *fields):
    return chart("tableEx", title, Values=fields)


def bar(title, category, measure):
    return chart("clusteredBarChart", title, Category=[category], Y=[measure])


def page(root, index, title, visuals):
    page_id = f"{index:020x}"
    prefix = f"{REPORT}/definition/pages/{page_id}"
    write(
        root,
        prefix + "/page.json",
        {
            "name": page_id,
            "displayName": title,
            "displayOption": "FitToPage",
            "height": 720,
            "width": 1280,
            "objects": {"background": props(color=colour("#F0F5F3"), transparency=literal(0))},
        },
        DEFINITION + "page/2.0.0",
    )
    for i, (x, y, w, h, visual) in enumerate(visuals):
        vid = f"{index:010x}{i + 1:010x}"
        write(
            root,
            f"{prefix}/visuals/{vid}/visual.json",
            {
                "name": vid,
                "position": {"x": x, "y": y, "width": w, "height": h, "z": i * 1000, "tabOrder": i},
                "visual": visual,
            },
            DEFINITION + "visualContainer/2.1.0",
        )
    return page_id


def generate(root: Path = OUT) -> None:
    write(
        root,
        NAME + ".pbip",
        {
            "version": "1.0",
            "artifacts": [{"report": {"path": REPORT}}],
            "settings": {"enableAutoRecovery": True},
        },
        "pbip/pbipProperties/1.0.0",
    )
    write(
        root,
        REPORT + "/definition.pbir",
        {"version": "4.0", "datasetReference": {"byPath": {"path": "../" + MODEL}}},
        "item/report/definitionProperties/2.0.0",
    )
    prefix = REPORT + "/definition/"
    write(root, prefix + "version.json", {"version": "2.0.0"}, DEFINITION + "versionMetadata/1.0.0")
    write(root, prefix + "report.json", {"themeCollection": {}}, DEFINITION + "report/2.1.0")
    semantic(root)
    revision = "Revisions.Revision"
    currency = "Controls.currency"
    overview = page(
        root,
        1,
        "01   Reconciliation",
        [
            (
                20,
                8,
                1240,
                85,
                heading(
                    "Daily reconciliation   /   15 January 2026",
                    "Synthetic snapshots     •     Select a revision to inspect its controls. "
                    "Amounts use target minus source.",
                ),
            ),
            (
                24,
                102,
                1232,
                146,
                grid(
                    "Batch decisions",
                    revision,
                    "Revisions.batch_status",
                    "Exact matches",
                    "Exception keys",
                    "Unkeyed rows",
                    "Rule hits",
                    "Quarantined rows",
                ),
            ),
            (
                24,
                264,
                735,
                225,
                grid(
                    "Comparable amounts by currency",
                    revision,
                    currency,
                    "Comparable source",
                    "Comparable target",
                    "Comparable delta",
                ),
            ),
            (
                24,
                505,
                735,
                191,
                grid(
                    "Before exclusions", revision, currency, "Raw source", "Raw target", "Raw delta"
                ),
            ),
            (775, 264, 481, 432, bar("Findings by rule", "Evidence.rule", "Rule hits")),
        ],
    )
    evidence = page(
        root,
        2,
        "02   Investigation",
        [
            (
                20,
                8,
                1240,
                85,
                heading(
                    "Exception investigation",
                    "Select a rule to trace individual hits. A missing side has no file reference. "
                    "Each amount is a signed count of minor units.",
                ),
            ),
            (24, 102, 465, 270, bar("Select a rule", "Evidence.rule", "Rule hits")),
            (
                505,
                102,
                751,
                270,
                grid(
                    "Financial evidence",
                    "Evidence.transaction_id",
                    "Evidence.rule",
                    "Evidence.source_amount_minor",
                    "Evidence.target_amount_minor",
                    "Evidence.delta_minor",
                    "Evidence.target_row",
                ),
            ),
            (
                24,
                388,
                1232,
                308,
                grid(
                    "Source records and counterpart lineage",
                    "Evidence.transaction_id",
                    "Evidence.rule",
                    "Evidence.source_file",
                    "Evidence.source_row",
                    "Evidence.source_status",
                    "Evidence.target_file",
                    "Evidence.target_row",
                    "Evidence.target_status",
                ),
            ),
        ],
    )
    ledger = page(
        root,
        3,
        "03   Ledger",
        [
            (
                20,
                8,
                1240,
                85,
                heading(
                    "Ledger and exclusions",
                    "Select a revision. Each ledger row represents a comparable key. "
                    "Quarantined records remain in the control counts.",
                ),
            ),
            (24, 102, 330, 190, grid("Select a revision", revision, "Revisions.batch_status")),
            (
                370,
                102,
                886,
                190,
                grid(
                    "Row controls by side",
                    revision,
                    "Controls.side",
                    currency,
                    "Controls.raw_rows",
                    "Controls.comparable_rows",
                    "Controls.quarantined_rows",
                    "Controls.unsummable_rows",
                ),
            ),
            (
                24,
                308,
                1232,
                388,
                grid(
                    "Eligible transactions in minor units",
                    revision,
                    "Comparison.transaction_id",
                    "Comparison.source_minor",
                    "Comparison.target_minor",
                    "Comparison.delta_minor",
                    "Comparison.delta_currency",
                    "Comparison.is_match",
                    "Comparison.source_row",
                    "Comparison.target_row",
                ),
            ),
        ],
    )
    write(
        root,
        prefix + "pages/pages.json",
        {"pageOrder": [overview, evidence, ledger], "activePageName": overview},
        DEFINITION + "pagesMetadata/1.0.0",
    )


if __name__ == "__main__":
    generate()
