"""Render the final CORA result as a paginated cohort report."""
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

import reportlab
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, TableStyle


FONT_DIR = Path(reportlab.__file__).parent / "fonts"
pdfmetrics.registerFont(TTFont("CoraSans", str(FONT_DIR / "Vera.ttf")))
pdfmetrics.registerFont(TTFont("CoraSansBold", str(FONT_DIR / "VeraBd.ttf")))
pdfmetrics.registerFontFamily("CoraSans", normal="CoraSans", bold="CoraSansBold")

INK = colors.HexColor("#13223A")
SUBTLE = colors.HexColor("#435570")
ACCENT = colors.HexColor("#174991")
PALE = colors.HexColor("#F2F6FB")
LINE = colors.HexColor("#D5DFEB")
MARGIN = 46

BODY = ParagraphStyle("body", fontName="CoraSans", fontSize=10, leading=15,
                      textColor=INK, spaceAfter=6)
BODY_WITH_DETAIL = ParagraphStyle("bodyWithDetail", parent=BODY, keepWithNext=True)
SECTION = ParagraphStyle("section", parent=BODY, fontName="CoraSansBold",
                         fontSize=13, leading=17, textColor=ACCENT,
                         spaceBefore=12, spaceAfter=5, keepWithNext=True)
TITLE = ParagraphStyle("title", parent=BODY, fontName="CoraSansBold",
                       fontSize=25, leading=30, spaceAfter=9, keepWithNext=True)
ENTRY = ParagraphStyle("entry", parent=BODY, fontName="CoraSansBold",
                       spaceBefore=4, spaceAfter=3, keepWithNext=True)
NOTE = ParagraphStyle("note", parent=BODY, fontSize=9, leading=13, textColor=SUBTLE)
CELL = ParagraphStyle("cell", parent=BODY, fontSize=9, leading=13, spaceAfter=0)
CELL_BOLD = ParagraphStyle("cellBold", parent=CELL, fontName="CoraSansBold")
CELL_RIGHT = ParagraphStyle("cellRight", parent=CELL, alignment=TA_RIGHT)
TABLE_HEAD = ParagraphStyle("tableHead", parent=CELL, fontName="CoraSansBold", textColor=colors.white)
PATH = ParagraphStyle("path", parent=NOTE, leftIndent=10, fontSize=8, leading=12)


def _object(value):
    return value if isinstance(value, dict) else {}


def _items(value):
    return value if isinstance(value, list) else []


def _text(value):
    if isinstance(value, (str, int, float)) and not isinstance(value, bool):
        return str(value).strip()
    return ""


def _markup(value):
    # Payload text is literal. Only report-owned markup reaches ReportLab.
    text = _text(value).translate(str.maketrans({"–": "-", "—": "-", "‑": "-", "−": "-"}))
    return escape(text).replace("\n", "<br/>")


def _paragraph(value, style=BODY):
    return Paragraph(_markup(value), style)


def _detail(label, value, style=NOTE):
    return Paragraph(f"<b>{_markup(label)}</b> {_markup(value)}", style)


def _status(value):
    return _text(value).replace("_", " ").capitalize()


def _criteria(story, title, criteria, prefix):
    story.append(_paragraph(title, SECTION))
    if not criteria:
        story.append(_paragraph("None specified.", NOTE))
        return

    for index, value in enumerate(criteria, 1):
        criterion = _object(value)
        rule_id = criterion.get("id") or f"{prefix}{index}"
        description = criterion.get("description") if criterion else value
        style = BODY_WITH_DETAIL if criterion.get("temporal") or criterion.get("revision_note") else BODY
        story.append(_detail(rule_id, description, style))
        if criterion.get("temporal"):
            story.append(_detail("Timing", criterion["temporal"]))
        if criterion.get("revision_note"):
            story.append(_paragraph(criterion["revision_note"], NOTE))


def _timing(story, definition):
    index = _object(definition.get("index_event"))
    rules = _items(definition.get("temporal_logic"))
    baseline = _object(definition.get("baseline_window"))
    followup = _object(definition.get("followup_window"))
    if not (index or rules or baseline or followup):
        return

    story.append(_paragraph("Index event and timing", SECTION))
    if index.get("description"):
        story.append(_detail("Index event", index["description"], BODY))
    if index.get("domain"):
        story.append(_detail("Domain", index["domain"]))
    for window, title, field, direction in (
        (baseline, "Baseline window", "days_before_index", "before"),
        (followup, "Follow-up window", "days_after_index", "after"),
    ):
        if _text(window.get(field)):
            style = BODY_WITH_DETAIL if window.get("description") else BODY
            story.append(_detail(title, f"{window[field]} days {direction} index", style))
        if window.get("description"):
            story.append(_paragraph(window["description"], NOTE))
    for index, value in enumerate(rules, 1):
        rule = _object(value)
        ids = ", ".join(_text(item) for item in _items(rule.get("criteria_ids")) if _text(item))
        story.append(_detail(f"T{index}", rule.get("rule") if rule else value, BODY_WITH_DETAIL if ids else BODY))
        if ids:
            story.append(_detail("Applies to", ids))


def _terminology(story, mappings):
    if not mappings:
        return

    story.append(_paragraph("Terminology mappings", SECTION))
    story.append(_paragraph("Patient counts describe individual catalog concepts. Cohort size requires patient-level verification.", NOTE))
    rows = [[_paragraph(label, TABLE_HEAD) for label in ("Criterion", "Standard concept", "ICD source codes", "Patients")]]
    for raw in mappings:
        mapping = _object(raw)
        criterion = _paragraph(mapping.get("criterion_id"), CELL)
        concepts = _items(mapping.get("mapped_concepts"))
        if not concepts:
            rows.append([criterion, _paragraph("No catalog concept mapped", CELL), "", ""])
            continue
        for raw_concept in concepts:
            concept = _object(raw_concept)
            code = " ".join(filter(None, (_text(concept.get("vocabulary_id")), _text(concept.get("concept_code")))))
            label = [_paragraph(concept.get("concept_name"), CELL_BOLD)]
            if code:
                label.append(_paragraph(code, CELL))
            concept_id = concept.get("concept_id")
            if isinstance(concept_id, float) and concept_id.is_integer():
                concept_id = int(concept_id)
            if _text(concept_id):
                label.append(_detail("OMOP ID", concept_id, CELL))
            if concept.get("match_type") == "reviewed":
                label.append(_paragraph("Approved in review", CELL))

            icd = []
            for field, title in (("icd10cm_source_codes", "ICD-10-CM"), ("icd9cm_source_codes", "ICD-9-CM fallback")):
                codes = ", ".join(filter(None, map(_text, _items(concept.get(field)))))
                if codes:
                    icd.append(_detail(title, codes, CELL))
            count = concept.get("patient_count")
            patients = f"{count:,.0f}" if isinstance(count, (int, float)) and not isinstance(count, bool) else ""
            rows.append([criterion, label, icd or _paragraph("None recorded", CELL), _paragraph(patients, CELL_RIGHT)])

    table = LongTable(rows, colWidths=[68, 196, 179, 65], repeatRows=1, splitInRow=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
        ("LINEBELOW", (0, 1), (-1, -1), 0.35, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(table)


def _verification(story, verification):
    criteria = _items(verification.get("criteria_verification"))
    if not (criteria or verification.get("summary")):
        return

    story.append(_paragraph("Catalog verification", SECTION))
    if verification.get("summary"):
        story.append(_paragraph(verification["summary"]))
    for raw in criteria:
        criterion = _object(raw)
        label = " · ".join(filter(None, (
            _text(criterion.get("criterion_id")), _status(criterion.get("status")),
        )))
        notes = _items(criterion.get("issues")) + _items(criterion.get("suggestions"))
        story.append(_detail(label, criterion.get("criterion_description"), BODY_WITH_DETAIL if notes else BODY))
        for note in notes:
            story.append(_paragraph(note, NOTE))


def _i2b2_paths(story, mappings):
    concepts = [
        (mapping.get("criterion_id"), concept)
        for mapping in map(_object, mappings)
        for concept in map(_object, _items(mapping.get("mapped_concepts")))
        if concept.get("i2b2_mapping")
    ]
    if not concepts:
        return

    story.append(_paragraph("i2b2 ontology paths", SECTION))
    for criterion, concept in concepts:
        mapping = _object(concept.get("i2b2_mapping"))
        label = " · ".join(filter(None, (
            _text(criterion), _text(concept.get("concept_name")),
            " ".join(filter(None, (_text(concept.get("vocabulary_id")), _text(concept.get("concept_code"))))),
        )))
        story.append(_paragraph(label, ENTRY))
        matches = _items(mapping.get("matches"))
        if not matches:
            status = "Ontology unavailable" if mapping.get("status") == "unavailable" else "No coded match"
            story.append(_paragraph(status, NOTE))
            continue
        match_type = "Via recorded ICD source code" if mapping.get("status") == "source_code" else "Exact vocabulary code"
        for raw in matches:
            match = _object(raw)
            code = " ".join(filter(None, (_text(match.get("vocabulary")), _text(match.get("code")))))
            story.append(_detail(match_type, " · ".join(filter(None, (_text(match.get("name")), code))), NOTE))
            if match.get("path"):
                story.append(_paragraph(match["path"], PATH))


def _page_footer(canvas, doc):
    width, height = doc.pagesize
    canvas.saveState()
    canvas.setStrokeColor(LINE)
    canvas.line(MARGIN, height - 40, width - MARGIN, height - 40)
    canvas.line(MARGIN, 39, width - MARGIN, 39)
    canvas.setFont("CoraSansBold", 9)
    canvas.setFillColor(ACCENT)
    canvas.drawString(MARGIN, height - 32, "CORA")
    canvas.setFont("CoraSans", 8)
    canvas.setFillColor(SUBTLE)
    canvas.drawRightString(width - MARGIN, 26, f"Page {doc.page}")
    canvas.restoreState()


def render_cohort_pdf(result):
    """Return a PDF stream containing the final definition and its catalog evidence."""
    definition = _object(result.get("refined_definition"))
    verification = _object(result.get("verification_status"))
    terminology = _object(result.get("terminology_mappings"))
    mappings = _items(terminology.get("terminology_mappings"))
    output = BytesIO()
    document = SimpleDocTemplate(
        output, pagesize=letter, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=55, bottomMargin=53,
        title="CORA cohort report", author="CORA",
    )

    story = [_paragraph("Cohort definition report", TITLE)]
    if verification.get("overall_status"):
        story.append(_detail("Catalog verification", _status(verification["overall_status"])))
    summary = definition.get("human_readable_summary")
    objective = definition.get("study_objective")
    if summary:
        story.append(_paragraph("Cohort definition", SECTION))
        story.append(_paragraph(summary))
    if objective and objective != summary:
        story.append(_paragraph("Study objective", SECTION))
        story.append(_paragraph(objective))
    _criteria(story, "Inclusion criteria", _items(definition.get("inclusion_criteria")), "I")
    _criteria(story, "Exclusion criteria", _items(definition.get("exclusion_criteria")), "E")
    _timing(story, definition)
    _terminology(story, mappings)
    _verification(story, verification)
    _i2b2_paths(story, mappings)

    document.build(story, onFirstPage=_page_footer, onLaterPages=_page_footer)
    output.seek(0)
    return output
