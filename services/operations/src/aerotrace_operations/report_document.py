"""Presentation of synthetic flight evidence, independent of the queue and storage."""

import io
from datetime import UTC, datetime
from html import escape

from reportlab.graphics.shapes import Drawing, Line, PolyLine, String
from reportlab.lib.colors import HexColor, white
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Flowable, KeepTogether, LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from .store import Data

NAVY = HexColor("#13243a")
TEAL = HexColor("#0b7069")
MUTED = HexColor("#52647a")
LINE = HexColor("#dce4ec")
PALE = HexColor("#f4f7fa")
AMBER = HexColor("#895415")
MARGIN = 42
WIDTH = A4[0] - MARGIN * 2 - 12

BODY = ParagraphStyle("Body", fontName="Helvetica", fontSize=9, leading=13, textColor=NAVY)
SMALL = ParagraphStyle("Small", parent=BODY, fontSize=8, leading=11, textColor=MUTED)
LABEL = ParagraphStyle("Label", parent=SMALL, fontName="Helvetica-Bold", textColor=TEAL)
TITLE = ParagraphStyle("Title", parent=BODY, fontName="Helvetica-Bold", fontSize=30, leading=34, spaceAfter=5)
SUBTITLE = ParagraphStyle("Subtitle", parent=BODY, fontSize=13, leading=17, textColor=MUTED, spaceAfter=14)
SECTION = ParagraphStyle(
    "Section",
    parent=BODY,
    fontName="Helvetica-Bold",
    fontSize=13,
    leading=17,
    spaceBefore=16,
    spaceAfter=6,
    keepWithNext=True,
)
TABLE_HEAD = ParagraphStyle("Table head", parent=SMALL, fontName="Helvetica-Bold", textColor=white)
VALUE = ParagraphStyle("Value", parent=BODY, fontName="Helvetica-Bold", fontSize=19, leading=23)
RIGHT = ParagraphStyle("Right", parent=SMALL, alignment=TA_RIGHT)
HIGH = ParagraphStyle("High", parent=TABLE_HEAD, textColor=AMBER)

METRIC_UNITS = {
    "altitude": "m",
    "battery": "V",
    "gps": "sat",
    "position_error": "m",
    "speed": "m/s",
    "vertical_rate": "m/s",
}
METRIC_NAMES = {"battery": "Battery voltage", "gps": "GPS satellite count"}


def paragraph(value: object, style: ParagraphStyle = BODY) -> Paragraph:
    message = "Not recorded" if value is None or value == "" else str(value)
    return Paragraph(escape(message).replace("\n", "<br/>"), style)


def metric_name(key: str) -> str:
    return METRIC_NAMES.get(key, key.replace("_", " ").capitalize())


def number(value: float | None, unit: str = "") -> str:
    return "Not recorded" if value is None else f"{value:.6g} {unit}".strip()


def timestamp(value: str | None) -> str | None:
    if not value:
        return None
    date = datetime.fromisoformat(value)
    if date.tzinfo is None:
        date = date.replace(tzinfo=UTC)
    return date.astimezone(UTC).strftime("%d %b %Y, %H:%M:%S UTC")


def table(headings: list[str], rows: list[list[Paragraph]], fractions: list[float]) -> LongTable:
    return LongTable(
        [[paragraph(heading, TABLE_HEAD) for heading in headings], *rows],
        colWidths=[WIDTH * fraction for fraction in fractions],
        repeatRows=1,
        splitInRow=1,
        hAlign="LEFT",
        style=TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [white, PALE]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 9),
                ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ("LINEBELOW", (0, 0), (-1, -1), 0.35, LINE),
            ]
        ),
    )


def fields(values: list[tuple[str, object]]) -> LongTable:
    return table(
        ["Field", "Recorded value"],
        [[paragraph(label, SMALL), paragraph(value)] for label, value in values],
        [0.28, 0.72],
    )


def chart(timeline: list[Data], x_key: str, y_key: str, x_title: str, y_title: str) -> Drawing | None:
    pairs = [(point[x_key], point[y_key]) for point in timeline if x_key in point and y_key in point]
    if len(pairs) < 2:
        return None
    x_values, y_values = zip(*pairs, strict=True)
    x_low, x_high = min(x_values), max(x_values)
    y_low, y_high = min(y_values), max(y_values)
    if x_low == x_high:
        x_low, x_high = x_low - 1, x_high + 1
    if y_low == y_high:
        y_low, y_high = y_low - 1, y_high + 1
    drawing = Drawing(WIDTH, 142)
    left, right, bottom, top = 62, WIDTH - 28, 38, 117
    for step in range(5):
        fraction = step / 4
        x = left + fraction * (right - left)
        y = bottom + fraction * (top - bottom)
        drawing.add(Line(left, y, right, y, strokeColor=LINE, strokeWidth=0.6))
        drawing.add(Line(x, bottom, x, top, strokeColor=LINE, strokeWidth=0.6))
        drawing.add(
            String(
                left - 7,
                y - 2,
                f"{y_low + fraction * (y_high - y_low):.8g}",
                textAnchor="end",
                fillColor=MUTED,
                fontSize=7,
            )
        )
        drawing.add(
            String(
                x,
                bottom - 13,
                f"{x_low + fraction * (x_high - x_low):.8g}",
                textAnchor="middle",
                fillColor=MUTED,
                fontSize=7,
            )
        )
    points = [
        (
            left + (x - x_low) * (right - left) / (x_high - x_low),
            bottom + (y - y_low) * (top - bottom) / (y_high - y_low),
        )
        for x, y in pairs
    ]
    drawing.add(PolyLine(points, strokeColor=TEAL, strokeWidth=1.5))
    drawing.add(String(left, top + 13, y_title, fillColor=MUTED, fontSize=8))
    drawing.add(String((left + right) / 2, 8, x_title, textAnchor="middle", fillColor=MUTED, fontSize=8))
    return drawing


def render(flight: Data, analysis: Data, issues: list[Data], runs: list[Data], report: Data) -> bytes:
    output = io.BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=81,
        bottomMargin=56,
        title=f"Flight evidence report | {flight['name']}",
        author="AeroTrace",
    )
    report_id = report["id"]
    generated_at = timestamp(report["generated_at"])
    width, height = A4

    def frame(canvas: Canvas, doc: SimpleDocTemplate) -> None:
        canvas.setFillColor(NAVY)
        canvas.rect(0, height - 62, width, 62, fill=1, stroke=0)
        canvas.setFillColor(HexColor("#57d3bd"))
        canvas.rect(MARGIN, height - 44, 3, 22, fill=1, stroke=0)
        canvas.setFont("Helvetica-Bold", 13)
        canvas.setFillColor(white)
        canvas.drawString(MARGIN + 12, height - 35, "AeroTrace")
        canvas.setFont("Helvetica", 8)
        canvas.drawRightString(width - MARGIN, height - 35, "SYNTHETIC DATA ONLY")
        canvas.setStrokeColor(LINE)
        canvas.line(MARGIN, 42, width - MARGIN, 42)
        canvas.setFillColor(MUTED)
        canvas.setFont("Helvetica", 7.5)
        canvas.drawString(MARGIN, 28, f"Report {report_id}  |  For engineering demonstration")
        canvas.drawRightString(width - MARGIN, 28, f"Page {doc.page}")

    metrics = analysis["metrics"]
    anomalies = analysis["anomalies"]
    open_issues = sum(issue["state"] not in {"CLOSED", "REJECTED"} for issue in issues)
    story: list[Flowable] = [
        paragraph("ENGINEERING EVIDENCE", LABEL),
        Spacer(1, 5),
        paragraph("Flight evidence report", TITLE),
        paragraph(flight["name"], SUBTITLE),
        fields(
            [
                ("Report ID", report_id),
                ("Generated (UTC)", generated_at),
                ("Vehicle / firmware", f"{flight['vehicle']} / {flight['firmware']}"),
                ("Campaign", flight["campaign"]),
            ]
        ),
        paragraph("Review summary", SECTION),
        table(
            ["Recorded duration", "Screening excursions", "Open linked issues"],
            [
                [
                    paragraph(number(metrics.get("duration"), "s"), VALUE),
                    paragraph(len(anomalies), VALUE),
                    paragraph(open_issues, VALUE),
                ]
            ],
            [1 / 3] * 3,
        ),
        Spacer(1, 6),
        paragraph(
            f"Linked evidence: {len(issues)} quality and {len(runs)} test run records. "
            "Screening uses the recorded synthetic rules and requires human review."
        ),
    ]
    story.extend([paragraph("Screening results", SECTION), paragraph(f"Rule set: {analysis['rules']}", SMALL)])
    if anomalies:
        rows = []
        for event in anomalies:
            low, high = event["expected_range"]
            bounds = [f">= {low:g}"] if low is not None else []
            if high is not None:
                bounds.append(f"<= {high:g}")
            rows.append(
                [
                    paragraph(number(event["timestamp"], "s")),
                    paragraph(metric_name(event["metric"])),
                    paragraph(event["severity"], HIGH if event["severity"] == "HIGH" else BODY),
                    paragraph(number(event["observed_value"], METRIC_UNITS.get(event["metric"], ""))),
                    paragraph(" and ".join(bounds) or "Not recorded"),
                    paragraph(event["id"], SMALL),
                ]
            )
        story.append(
            table(
                ["Time", "Signal", "Severity", "Observed", "Expected", "Evidence ID"],
                rows,
                [0.11, 0.18, 0.13, 0.13, 0.14, 0.31],
            )
        )
    else:
        story.append(paragraph("No excursions recorded in the available channels.", SMALL))

    timeline = analysis.get("timeline", [])
    for title, x_key, y_key, x_title, y_title in (
        ("Battery voltage trace", "seconds", "battery", "Recorded time (s)", "Battery voltage (V)"),
        ("Altitude trace", "seconds", "altitude", "Recorded time (s)", "Altitude (m)"),
        ("Recorded ground track", "lon", "lat", "Longitude (deg)", "Latitude (deg)"),
    ):
        plot = chart(timeline, x_key, y_key, x_title, y_title)
        if plot:
            story.append(KeepTogether([paragraph(title, SECTION), plot]))

    story.append(paragraph("Measurement summary", SECTION))
    measurement_rows = []
    for key in sorted(key[:-5] for key in metrics if key.endswith("_mean")):
        unit = METRIC_UNITS.get(key, "")
        measurement_rows.append(
            [
                paragraph(metric_name(key)),
                *[paragraph(number(metrics.get(f"{key}_{stat}"), unit), RIGHT) for stat in ("min", "mean", "max")],
            ]
        )
    if measurement_rows:
        story.append(table(["Measurement", "Minimum", "Mean", "Maximum"], measurement_rows, [0.4, 0.2, 0.2, 0.2]))
    else:
        story.append(paragraph("No channel aggregates were recorded.", SMALL))
    if "link_events" in metrics:
        story.append(paragraph(f"Recorded link events: {metrics['link_events']}", SMALL))

    story.extend(
        [
            paragraph("Source and configuration records", SECTION),
            fields(
                [
                    ("Flight ID", flight["id"]),
                    ("Flight record revision", flight.get("revision")),
                    ("Operator", flight.get("operator")),
                    ("Mission", flight.get("mission")),
                    ("Analysis ID", analysis["id"]),
                    ("Analysis recorded (UTC)", timestamp(analysis.get("created_at"))),
                    ("Report requested (UTC)", timestamp(report.get("requested_at"))),
                    ("Telemetry log ID", analysis["log_id"]),
                    ("Configuration snapshot ID", flight.get("snapshot_id")),
                    ("Snapshot SHA-256", flight.get("snapshot_hash")),
                    ("As-tested manifest SHA-256", flight.get("as_tested_sha256")),
                    ("Bill of materials ID", flight.get("bom_id")),
                ]
            ),
            paragraph("Recorded installed parts", SECTION),
        ]
    )
    parts = flight.get("parts", [])
    if parts:
        story.append(
            table(
                ["Part number", "Serial number", "Lot ID"],
                [[paragraph(part.get(key)) for key in ("part_number", "serial_number", "lot_id")] for part in parts],
                [0.27, 0.31, 0.42],
            )
        )
    else:
        story.append(paragraph("No part records were captured with this flight.", SMALL))

    story.append(paragraph("Linked test runs", SECTION))
    if runs:
        story.append(
            table(
                ["Test run and case IDs", "Result / state", "Recorded evidence"],
                [
                    [
                        paragraph(f"Run {run.get('id', 'not recorded')}\nCase {run['case_id']}", SMALL),
                        paragraph(f"{run['result']} / {run['state']}"),
                        paragraph(run["evidence"]),
                    ]
                    for run in runs
                ],
                [0.36, 0.19, 0.45],
            )
        )
    else:
        story.append(paragraph("No test runs are linked to this flight.", SMALL))

    story.append(paragraph("Linked quality records", SECTION))
    if not issues:
        story.append(paragraph("No issues are linked to this flight.", SMALL))
    for issue in issues:
        story.append(paragraph(issue["name"], SECTION))
        evidence = [
            ("Issue ID", issue["id"]),
            ("Record revision", issue.get("revision")),
            ("Category / state", f"{issue['category']} / {issue['state']}"),
        ]
        for key, name in (
            ("root_cause", "Root cause"),
            ("corrective", "Corrective action"),
            ("preventive", "Preventive action"),
            ("retest_run_id", "Retest run ID"),
        ):
            if issue.get(key):
                evidence.append((name, issue[key]))
        if comparison := issue.get("comparison"):
            before, after = comparison["anomalies"]
            evidence.extend(
                [
                    ("Retest excursions", f"{before} before / {after} after"),
                    ("Original analysis ID", comparison["before"]),
                    ("Retest analysis ID", comparison["after"]),
                ]
            )
        story.append(fields(evidence))
        if issue["history"]:
            story.extend(
                [
                    Spacer(1, 5),
                    table(
                        ["Recorded at (UTC)", "Decision state", "Evidence"],
                        [
                            [
                                paragraph(timestamp(item["at"]), SMALL),
                                paragraph(item["state"]),
                                paragraph(item["evidence"]),
                            ]
                            for item in issue["history"]
                        ],
                        [0.25, 0.23, 0.52],
                    ),
                ]
            )
    document.build(story, onFirstPage=frame, onLaterPages=frame)
    return output.getvalue()
