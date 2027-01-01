"""Render the same immutable evidence as offline HTML and Markdown."""

import csv
from html import escape
from pathlib import Path
from string import Template

from . import ROOT

CONTROL_HEADERS = (
    "Currency",
    "Population",
    "Source rows",
    "Target rows",
    "Source",
    "Target",
    "Delta",
)
HIT_HEADERS = ("Key / date", "Rule", "Source", "Target", "Delta")
ISSUE_HEADERS = ("Transaction", "Rule", "Side", "First run", "Resolved run")


def money(cents: int) -> str:
    whole, fraction = divmod(abs(cents), 100)
    return f"{'-' if cents < 0 else ''}{whole}.{fraction:02d}"


def _controls(result: dict) -> list:
    controls = {(r["currency"], r["side"]): r for r in result["controls"]}
    rows = []
    for currency, totals in sorted(result["totals_minor"].items()):
        for name in ("raw", "quarantined", "comparable"):
            amounts = totals[name]
            counts = [
                str(controls.get((currency, side), {}).get(f"{name}_rows", 0))
                for side in ("source", "target")
            ]
            rows.append(
                [
                    currency,
                    name.title(),
                    *counts,
                    *(money(amounts[k]) for k in ("source", "target", "delta")),
                ]
            )
    return rows


def _reference(row: dict, side: str) -> str:
    number = row[f"{side}_row"]
    if not number:
        return "—"
    return (
        f"{row[f'{side}_file']} · row {number}\n"
        f"{row[f'{side}_amount_minor']} minor · {row[f'{side}_currency']} · "
        f"{row[f'{side}_status']}"
    )


def _evidence(directory: Path) -> list:
    rows = []
    with (directory / "exceptions.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            delta = row["delta_minor"]
            currency = row["source_currency"] or row["target_currency"]
            rows.append(
                [
                    (row["transaction_id"] or "(empty)") + "\n" + row["business_date"],
                    row["rule"],
                    _reference(row, "source"),
                    _reference(row, "target"),
                    f"{currency} {money(int(delta))}" if delta else "—",
                ]
            )
    return rows


def _html_table(name: str, headings: tuple, rows: list) -> str:
    if not rows:
        return ""
    headers = "".join(f'<th scope="col">{h}</th>' for h in headings)
    body = "".join("<tr>" + "".join(f"<td>{escape(v)}</td>" for v in row) + "</tr>" for row in rows)
    return (
        f'<div class="scroll" tabindex="0"><table id="{name}">'
        f"<thead><tr>{headers}</tr></thead><tbody>{body}</tbody></table></div>"
    )


def _md(value: str) -> str:
    # Prevent table breaks, links and inline HTML from untrusted raw fields.
    if value.replace("_", "").isalpha():
        return value
    return "".join(
        f"&#{ord(c)};" if c in r"\|<>[]()*_`&~!" else c
        for c in value.replace("\r", "").replace("\n", " / ")
    )


def _markdown_table(headers: tuple, rows: list) -> str:
    if not rows:
        return ""
    lines = [" | ".join(headers), " | ".join(["---"] * len(headers))]
    lines += [" | ".join(map(_md, row)) for row in rows]
    return "\n".join(f"| {line} |" for line in lines)


def _filters(hits: dict) -> str:
    if not hits:
        return ""
    options = "".join(
        f'<option value="{escape(rule)}">{escape(rule)} ({count})</option>'
        for rule, count in hits.items()
    )
    return (
        '<label><output id="visible" aria-live="polite"></output> &nbsp; Rule &nbsp; '
        '<select id="rule"><option value="">All rules</option>' + options + "</select></label>"
    )


def render(directory: Path, result: dict, episodes: list) -> None:
    controls = _controls(result)
    hits = _evidence(directory)
    status = result["status"]
    day = result["business_date"]
    message = (
        "All comparable keys match. No records were quarantined."
        if status == "PASS"
        else "Investigate the exceptions before accepting this snapshot."
    )
    metrics = [
        ("Matched keys", result["matched_keys"]),
        ("Exception keys", result["exception_keys"]),
        ("Unkeyed rows", result["unkeyed_rows"]),
        ("Rule hits", len(hits)),
    ]
    counts = " · ".join(
        f"{side.title()} rows {result['raw_rows'][side]} "
        f"({result['quarantined_rows'][side]} quarantined, "
        f"{result['unsummable_rows'][side]} unsummable)"
        for side in ("source", "target")
    )
    note = (
        "Each row is one rule hit. Raw amounts use minor units. "
        "Multiple hits can refer to the same key."
        if hits
        else "No rule hits."
    )
    history = (
        f"{result['open_count']} open · {result['opened_count']} newly detected · "
        f"{result['resolved_count']} resolved in this run"
    )
    sources = [
        [side.title(), info["file"], info["sha256"]] for side, info in result["inputs"].items()
    ]
    source_headers = ("Side", "Snapshot", "SHA-256")
    template = Template((ROOT / "templates/report.html").read_text(encoding="utf-8"))
    html = template.substitute(
        status=status,
        day=day,
        message=message,
        counts=counts,
        evidence_note=note,
        metrics="".join(f"<div>{label}<b>{count}</b></div>" for label, count in metrics),
        controls=_html_table("controls", CONTROL_HEADERS, controls),
        hits=_html_table("hits", HIT_HEADERS, hits),
        filter=_filters(result["rule_hits"]),
        episodes=_html_table("episodes", ISSUE_HEADERS, episodes),
        history=history,
        sources=_html_table("sources", source_headers, sources),
        run_id=result["run_id"],
        rules=escape(result["rule_version"]),
        version=escape(result["processing_version"]),
        finished=result["finished_at"],
    )
    markdown = "\n\n".join(
        [
            f"# Daily reconciliation · {day} · {status}",
            message,
            " · ".join(f"{k} **{v}**" for k, v in metrics),
            "## Control totals",
            "Differences are target minus source in local currency.",
            _markdown_table(CONTROL_HEADERS, controls),
            counts,
            "## Transaction evidence",
            note,
            _markdown_table(HIT_HEADERS, hits),
            "## Issue history",
            history,
            _markdown_table(ISSUE_HEADERS, episodes),
            "## Input lineage",
            _markdown_table(source_headers, sources),
            f"Run `{result['run_id']}` · Rules {result['rule_version']} · "
            f"Processing {result['processing_version']} · {result['finished_at']}",
        ]
    )
    for name, body in [("report.html", html), ("report.md", markdown)]:
        path = directory / name
        path.write_text(body, encoding="utf-8", newline="")
        if path.read_bytes() != body.encode("utf-8"):
            raise ValueError(f"Incomplete report: {name}")
