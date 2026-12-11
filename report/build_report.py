"""Build the Phase I Word report from the measured evaluation files."""
import argparse
import json
import re
from pathlib import Path

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
EVAL = PROJECT / "evaluation"
TITLE = "A Speaker-Aware and Evidence-Grounded Framework for Intelligent Meeting Analysis"
PEOPLE = [("Mayank Karki", "2319098"), ("Nitin Kandpal", "2319188"), ("Mahima Joshi", "2319055")]
LITERATURE = [line.split("|") for line in (HERE / "literature.tsv").read_text().splitlines()]
CONTENT_MM = 154
FIGURES = {
    "architecture": [("4.1", "MeetAssit System Architecture")],
    "outputs": [("6.1", "Minutes from the Scripted Design Review"),
                ("6.2", "Summary from an AMI Meeting")],
}
TABLES = {
    "survey": [("2.1", "Comparison of Existing Work")],
    "modules": [("4.1", "Major Modules")],
    "hardware": [("5.1", "Hardware Requirements")],
    "software": [("5.2", "Software Requirements")],
    "input": [("6.1", "Selected Transcript Lines from CONTROL-01")],
    "dataset": [("6.2", "Test Recordings")],
    "results": [("6.3", "Word and Speaker Results by Group"),
                ("6.4", "Results on the Scripted Clips")],
    "verification": [("6.5", "Prototype Checks and Status")],
}
TECHNICAL = [
    ('A. Yang et al., “Qwen2.5 technical report,” 2024, arXiv:2412.15115.', "https://arxiv.org/abs/2412.15115"),
    ('Qwen Team, “Qwen2.5-3B-Instruct-GGUF,” Hugging Face, model repository. Accessed: Dec. 11, 2026. [Online]. Available:', "https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF"),
    ('SYSTRAN, “faster-whisper,” GitHub, software repository. Accessed: Dec. 11, 2026. [Online]. Available:', "https://github.com/SYSTRAN/faster-whisper"),
    ('OpenNMT, “CTranslate2,” GitHub, software repository. Accessed: Dec. 11, 2026. [Online]. Available:', "https://github.com/OpenNMT/CTranslate2"),
    ('Next-gen Kaldi maintainers, “Sherpa-ONNX speaker diarization,” project documentation. Accessed: Dec. 11, 2026. [Online]. Available:', "https://k2-fsa.github.io/sherpa/onnx/speaker-diarization/index.html"),
    ('H. Wang, S. Zheng, Y. Chen, L. Cheng, and Q. Chen, “CAM++: A fast and efficient network for speaker verification using context-aware masking,” in Proc. Interspeech, 2023, pp. 5301–5305, doi: 10.21437/Interspeech.2023-1513.', "https://www.isca-archive.org/interspeech_2023/wang23ha_interspeech.html"),
    ('GGML contributors, “llama.cpp,” ver. b7200, GitHub, software release. Accessed: Dec. 11, 2026. [Online]. Available:', "https://github.com/ggml-org/llama.cpp/releases/tag/b7200"),
    ('AMI Consortium, “AMI corpus download,” University of Edinburgh, audio and manual annotations, ver. 1.6.2. Accessed: Dec. 11, 2026. [Online]. Available:', "https://groups.inf.ed.ac.uk/ami/download/"),
    ('FluidInference, “AMI corpus mirror,” Hugging Face, dataset repository. Accessed: Dec. 11, 2026. [Online]. Available:', "https://huggingface.co/datasets/FluidInference/ami-corpus-mirror"),
]


def element(tag, **attributes):
    node = OxmlElement("w:" + tag)
    for k, v in attributes.items():
        node.set(qn("w:" + k), str(v))
    return node


def styled_font(style, size, bold=False):
    style.font.name = "Times New Roman"
    style.font.size = Pt(size)
    style.font.bold = bold
    style.font.color.rgb = RGBColor(0, 0, 0)
    fonts = style._element.rPr.rFonts
    for attribute in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
        fonts.attrib.pop(qn("w:" + attribute), None)


def create():
    global doc
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Mm(210), Mm(297)
    sec.left_margin, sec.right_margin = Mm(31), Mm(25)
    sec.top_margin, sec.bottom_margin = Mm(19), Mm(19)
    sec.footer_distance = Mm(9)
    style = doc.styles["Normal"]
    styled_font(style, 11.5)
    pf = style.paragraph_format
    pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf.line_spacing = 1.38
    pf.space_after = Pt(7)
    for name, size, bold, before, after in [
            ("Title", 17, True, 0, 13), ("Heading 1", 17, True, 0, 14),
            ("Heading 2", 13, True, 8, 4), ("Heading 3", 15, True, 0, 7),
            ("Caption", 10, True, 4, 5), ("Small Text", 10, False, 0, 6),
            ("Reference", 10.5, False, 0, 8), ("Cell Text", 10.6, False, 0, 0),
            ("Survey Cell", 9.1, False, 0, 0), ("Index Entry", 11, False, 0, 4)]:
        st = doc.styles[name] if name in doc.styles else doc.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
        st.base_style = style
        styled_font(st, size, bold)
        for border in st._element.xpath("./w:pPr/w:pBdr"):
            border.getparent().remove(border)
        st.paragraph_format.space_before = Pt(before)
        st.paragraph_format.space_after = Pt(after)
        st.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        st.paragraph_format.line_spacing = 1.12
        if name in ("Title", "Heading 1", "Heading 2", "Heading 3"):
            st.paragraph_format.keep_with_next = True
        if name == "Reference":
            st.paragraph_format.left_indent = Mm(9)
            st.paragraph_format.first_line_indent = Mm(-9)
            st.paragraph_format.tab_stops.add_tab_stop(Mm(9))
    footer = sec.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer._p.append(element("fldSimple", instr="PAGE"))
    doc.core_properties.title = TITLE
    doc.core_properties.subject = "Major Project Phase I Progress Report"
    doc.core_properties.author = "Mayank Karki, Nitin Kandpal, Mahima Joshi"
    doc.core_properties.keywords = "meeting minutes, speech recognition, speaker diarization, Qwen, AMI"


def p(text, style=None, center=False, bold=False, size=None):
    para = doc.add_paragraph(style=style)
    if center:
        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = para.add_run(text)
    if bold:
        run.bold = True
    if size:
        run.font.size = Pt(size)
    return para


def body(heading, *paras):
    p(heading, "Heading 2")
    for para in paras:
        p(para)


def caption(text, table=False):
    para = p(text, "Caption", center=True)
    if table:
        para.paragraph_format.keep_with_next = True
    return para


def table(headers, rows, proportions, *, survey=False):
    tab = doc.add_table(rows=1, cols=len(headers))
    tab.style = "Table Grid"
    tab.autofit = False
    tab.alignment = WD_TABLE_ALIGNMENT.CENTER
    width = CONTENT_MM
    for column, fraction in zip(tab.columns, proportions):
        column.width = Mm(width * fraction)
    ppr = tab._tbl.tblPr
    edges = element("tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        edges.append(element(edge, val="single", sz=4, color="000000"))
    ppr.append(edges)
    margins = element("tblCellMar")
    for edge in ("top", "bottom", "left", "right"):
        margins.append(element(edge, w=55 if survey else 70, type="dxa"))
    ppr.append(margins)
    for i, data in enumerate((headers, *rows)):
        row = tab.rows[0] if not i else tab.add_row()
        row._tr.get_or_add_trPr().append(element("cantSplit"))
        if not i:
            row._tr.get_or_add_trPr().append(element("tblHeader", val=1))
        for j, (cell, value) in enumerate(zip(row.cells, data)):
            cell.width = Mm(width * proportions[j])
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP if survey else WD_CELL_VERTICAL_ALIGNMENT.CENTER
            para = cell.paragraphs[0]
            para.style = "Survey Cell" if survey else "Cell Text"
            para.add_run(str(value)).bold = not i
    doc.add_paragraph().paragraph_format.space_after = Pt(0)
    return tab


def render_body(lines, inserts):
    for line in lines:
        if line.startswith("#"):
            p(line[1:], "Heading 2")
        elif line.startswith("!"):
            inserts[line[1:]]()
        elif re.match(r"^\d+\. ", line):
            para = p(line)
            para.paragraph_format.left_indent = Mm(6)
            para.paragraph_format.first_line_indent = Mm(-5)
        elif line:
            p(line)


def stamp(seconds):
    seconds = int(seconds)
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def pct(n, d):
    return f"{100 * n / d:.1f}%" if d else "—"


def wer(data):
    a = data.get("wer", {})
    return pct(a.get("errors", 0), a.get("words", 0))


def der(data):
    a = data.get("der", {})
    return pct(sum(a.get(k, 0) for k in ("miss", "false_alarm", "confusion")), a.get("reference_frames", 0))


def metric_rows(totals):
    return [(kind, f'{v["completed"]}/{v["recordings"]}', f'{v["audio_seconds"] / 60:.2f}',
             wer(v), der(v), str(v["median_s"])) for kind, v in totals.items()]


def image(figure, width):
    if not figure or not figure.is_file():
        return False
    para = doc.add_paragraph()
    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    para.add_run().add_picture(str(figure), width=Mm(width))
    return True


def figure(key, path, width, index=0):
    number, name = FIGURES[key][index]
    if not image(path, width):
        raise FileNotFoundError(path)
    caption(f"Fig. {number} {name}")


def titled_table(key, headers, rows, widths, index=0, *, survey=False):
    number, name = TABLES[key][index]
    caption(f"Table {number} {name}", True)
    table(headers, rows, widths, survey=survey)


def cover(logo):
    para = p("A Report", center=True, bold=True, size=15)
    para.paragraph_format.space_before = Pt(21)
    p("On", center=True, bold=True, size=14)
    p(TITLE, "Title", center=True)
    p("Major Project Phase I Report", center=True, bold=True, size=16)
    p("Submitted in partial fulfilment of the requirement for the award of the degree of", center=True)
    for text in ("BACHELOR OF TECHNOLOGY", "IN", "COMPUTER SCIENCE & ENGINEERING"):
        para = p(text, center=True, bold=True, size=13)
        para.paragraph_format.space_after = Pt(3)
    p("Submitted by", center=True, bold=True)
    for name, roll in PEOPLE:
        p(f"{name}    {roll}", center=True)
    for text in ("Under the Guidance of", "Ms. Sudhani Verma", "Assistant Professor"):
        para = p(text, center=True, bold=True)
        para.paragraph_format.space_after = Pt(2)
    p("Project Team ID  CSE27-453", center=True, bold=True)
    image(logo, 33)
    for text in ("Department of Computer Science and Engineering", "Graphic Era Hill University",
                 "Dehradun, Uttarakhand", "December 2026"):
        para = p(text, center=True, bold=True, size=13)
        para.paragraph_format.space_after = Pt(2)


def certificate():
    p("CERTIFICATE", "Heading 1", center=True)
    p(f'This is to certify that the major project Phase I report entitled “{TITLE}” is submitted by Mayank Karki (2319098), Nitin Kandpal (2319188), and Mahima Joshi (2319055) in partial fulfilment of the requirements for the degree of Bachelor of Technology in Computer Science and Engineering, Graphic Era Hill University, Dehradun.')
    p("The undersigned may certify the submitted work after reviewing the report and supporting prototype.")
    p("")
    for text in ("Supervisor’s signature  __________________________________", "Ms. Sudhani Verma",
                 "Assistant Professor", "Department of Computer Science and Engineering",
                 "Graphic Era Hill University, Dehradun, India", "Date  ____________________"):
        p(text)


def declaration():
    p("CANDIDATE’S DECLARATION", "Heading 1", center=True)
    p(f'We submit the major project Phase I report entitled “{TITLE}” in partial fulfilment of the requirements for the degree of Bachelor of Technology in Computer Science and Engineering at Graphic Era Hill University, Dehradun.')
    p("By signing, we confirm that we have reviewed the report, credited third-party material and software, and disclosed assistance in accordance with the university’s requirements.")
    p("")
    for name, roll in PEOPLE:
        p(f"{name}    {roll}    Signature  ____________________")
    p("Date  ____________________")


def abstract(totals):
    p("Abstract", "Heading 1", center=True)
    c, a = totals["Controlled"], totals["AMI"]
    p("Our project asks whether speaker labels and supporting transcript lines can make automatic meeting minutes more reliable. MeetAssit is the Phase I prototype. Whisper turns English audio into text and a diarization model estimates who spoke when. Qwen2.5-3B-Instruct chooses lines for the summary and minutes. Each entry links back to what was said and when.")
    p(f'We tested {c["completed"]} scripted recordings and {a["completed"]} excerpts from the AMI Meeting Corpus. Word error rate was {wer(c)} on the scripted clips and {wer(a)} on AMI. Speaker diarization error rate was {der(c)} and {der(a)}, respectively.')
    actions = c["classification"]["actions"]
    decisions = c["classification"]["decisions"]
    owners = c["fields"]
    p(f'On the scripted clips the app found {decisions["tp"]} of {decisions["tp"] + decisions.get("fn", 0)} decisions and {actions["tp"]} of {actions["tp"] + actions.get("fn", 0)} actions. It got {owners["owner_ok"]} of {owners["matched_actions"]} owners right. Across all recordings, {c["linked"] + a["linked"]} entries matched their cited transcript lines. We still need to check all of the AMI decisions and actions by hand before giving an accuracy score for those categories.')
    p("Keywords", bold=True).add_run("  automatic speech recognition, meeting minutes, speaker diarization, language models, transcript evidence").bold = False


def survey():
    rows = []
    for i, (author, title, reference, _, method, data, finding, gap) in enumerate(LITERATURE, 1):
        year = re.search(r"\b20\d{2}\b", reference)[0]
        names = re.split(r",| and | et al\.", author)
        surname = names[0].split()[-1]
        if " and " in author and "," not in author:
            short_author = f"{surname} and {names[1].split()[-1]}"
        else:
            short_author = f"{surname} et al." if len(names) > 1 else surname
        rows.append((i, f"{short_author}, {year} [{i}]", title, method, data, finding, gap))
    titled_table("survey", ["S. No.", "Author(s) & Year", "Title", "Methodology / Technique",
                           "Dataset / Experimental Setup", "Key Findings", "Limitations / Research Gap"],
                 rows, [.060, .129, .206, .142, .145, .150, .168], survey=True)


def modules():
    titled_table("modules", ["Module", "Purpose"], [
        ("Audio preparation", "Read the file and convert it to mono at 16 kHz"),
        ("Speech and speaker processing", "Recognize words and estimate who spoke when"),
        ("Qwen", "Choose transcript IDs for the summary and minutes"),
        ("Evidence checks", "Verify the IDs and check the wording of decisions and actions"),
        ("Browser", "Show results, play the cited audio and download the minutes"),
    ], [.33, .67])


def hardware():
    titled_table("hardware", ["Component", "Use"], [
        ("MacBook Air with Apple M4 and 16 GB RAM", "Machine used to build and test the local prototype"),
        ("Mayank SSD", "Stores the application, model files and test recordings"),
        ("Audio playback device", "Lets a reviewer check the audio behind a note"),
    ], [.52, .48])


def software():
    titled_table("software", ["Software", "Use"], [
        ("Python 3.12 and a local HTTP server", "Run the analysis and serve the web interface"),
        ("HTML, CSS and JavaScript", "Build the upload form, results tabs and playback controls"),
        ("FFmpeg and Whisper small.en", "Convert audio and recognize English speech"),
        ("sherpa-onnx with pyannote and CAM++", "Estimate speaker activity and group voices"),
        ("Qwen2.5-3B-Instruct Q4_K_M and llama.cpp b7200", "Select useful transcript lines on the CPU"),
    ], [.52, .48])


def sample_input(control):
    rows = []
    for u in control["transcript"]:
        if u["id"] not in (1, 3, 4):
            continue
        rows.append((f'U{u["id"]}', stamp(u["start"]), u["text"]))
    titled_table("input", ["Line", "Time", "Recognized words"], rows, [.13, .15, .72])


def sample_outputs(control, screenshot):
    action = control["minutes"]["actions"][0]
    p(f'The design review produced a decision for the compact layout and the action shown in Fig. 6.1. The app assigned the action to {action["owner"]} and kept {action["due"]} as the due date. Clicking the timestamp plays the part of the recording where the speaker makes the promise.')
    figure("outputs", screenshot, 146)
    p("Fig. 6.2 shows a summary line selected from AMI-ES2004a, a 55-second clip from a public meeting.")
    figure("outputs", HERE / "prototype-ami.jpg", 146, index=1)


def dataset(totals):
    c, a = totals["Controlled"], totals["AMI"]
    p("For the scripted tests, we used six topics and five scenarios per topic. The scenarios included a clear decision, a named owner, a first-person promise, an open proposal and a reversal. We made the clips with macOS voices and saved the expected lines and fields with each test.")
    p("For AMI, we used the headset mix from the collection [38] or its published mirror [39]. We took one excerpt from each meeting, from 00:35 to about 01:30. The recording manifest gives the source and timing for each clip.")
    titled_table("dataset", ["Group", "Clips", "What we compared"], [
        ("Scripted recordings", c["recordings"], "Known words, speaker times, decisions, actions and owners"),
        ("Public AMI excerpts", a["recordings"], "Reference words and speaker times"),
    ], [.30, .12, .58])
    body("Scoring",
         "Word error rate (WER) counts words that are missing, added or changed, divided by the number of reference words. Diarization error rate (DER) counts missed speech, speech detected in the wrong place and speech marked under the wrong voice. We scored 20 ms frames, included overlap and applied no tolerance at speaker boundaries.",
         "For the scripted decisions and actions, we match selected lines to the reference turns by timing. Precision is the share of selections that match and recall is the share of expected turns found. F1 combines these two measures. We check owners and deadlines on the actions that match. A separate check confirms that every displayed quote matches the cited transcript line.")


def results(totals, recordings):
    c, a = totals["Controlled"], totals["AMI"]
    n = sum(v["completed"] for v in totals.values())
    has_summary = sum(r.get("entries", {}).get("summary", 0) > 0 for r in recordings)
    p(f'All {n} recordings ran through the app. We got a summary for {has_summary} of them. The two without summaries were AMI excerpts. Table 6.3 includes the word and speaker scores for both groups.')
    titled_table("results", ["Group", "Completed", "Audio min", "WER", "DER", "Median time"], [
        (kind, complete, minutes, error, speaker_error, f"{time} s")
        for kind, complete, minutes, error, speaker_error, time in metric_rows(totals)
    ], [.23, .15, .15, .14, .14, .19])
    rows = []
    for key, label in (("decisions", "Decision"), ("actions", "Action"),
                       ("open_items", "Open item"), ("summary", "Summary highlight")):
        values = c["classification"][key]
        tp, fp, fn = (values.get(k, 0) for k in ("tp", "fp", "fn"))
        rows.append((label, tp, fp, fn, pct(tp, tp + fp), pct(tp, tp + fn), pct(2 * tp, 2 * tp + fp + fn)))
    titled_table("results", ["Type", "TP", "FP", "FN", "Precision", "Recall", "F1"], rows,
                 [.24, .09, .09, .09, .17, .15, .17], index=1)
    fields = c["fields"]
    p(f'The app got the owner right on {fields["owner_ok"]} of {fields["matched_actions"]} matched actions. The due field agreed with the reference in {fields["due_ok"]} cases, including cases with no specified deadline. All {c["linked"] + a["linked"]} displayed entries matched their cited transcript lines. We used the AMI annotations to score the words and speaker times. To score AMI decisions and actions, a reviewer would need to label those outcomes for the same excerpts.')
    p("TP, FP and FN mean true positives, false positives and false negatives. The median time is the sum of the processing stages for each recording, measured on the Mac CPU.", "Small Text")


def verification(checks):
    titled_table("verification", ["Check", "Outcome", "What we checked"],
                 [(row["check"], row["outcome"], row["evidence"]) for row in checks],
                 [.33, .16, .51])
    body("Errors We Found",
         "In CONTROL-24, Qwen selected an approval that the next line canceled. The app dropped the canceled entry but missed the replacement. We also found two incorrect owners in the scripted clips. In AMI-ES2004d, the speaker may have been reporting an earlier decision about a kinetic charger. Listening to the lines around that entry is important.")
    body("Work Planned for Phase II",
         "We plan to test four versions on the same meetings, with speaker labels and evidence checks switched on and off. We would also swap, merge or remove some speaker labels and check how often the owner of an “I will” commitment changes. Independent reviewers would label decisions and actions so we can measure wrong owners, unsupported claims and whether the cited lines support each entry.",
         "The full recording list and per-file outputs are in the project’s evaluation folder. The README explains how to run the app or repeat the tests.")


def refer(index, text, url):
    para = p(f"[{index}]\t{text}", "Reference")
    para.add_run(" " + url).font.size = Pt(9)


def chapter_pages():
    for block in (HERE / "chapters.txt").read_text().strip().split("\n\n@"):
        lines = block.lstrip("@").splitlines()
        number, title, heading = lines[0].split("|")
        yield int(number), title, heading, lines[1:]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--logo", type=Path, default=HERE / "university-emblem.png")
    parser.add_argument("--screenshot", type=Path, default=HERE / "prototype-minutes.jpg")
    parser.add_argument("--output", type=Path, default=HERE / "MeetAssit_Phase_I_Report.docx")
    parser.add_argument("--survey-pages", type=int, default=3)
    args = parser.parse_args()
    data = json.loads((EVAL / "results.json").read_text())
    checks = json.loads((EVAL / "verification.json").read_text())
    control = json.loads((EVAL / "results" / "CONTROL-01.json").read_text())["pipeline"]
    assert len(LITERATURE) == 30
    create()
    pages = []
    contents = []
    marker_pages = {}
    next_page = 1

    def add(fn, title=None, sections=(), markers=(), span=1):
        nonlocal next_page
        if title:
            contents.append((title, next_page, False))
        contents.extend((section, next_page, True) for section in sections)
        marker_pages.update((marker, next_page) for marker in markers)
        pages.append(fn)
        next_page += span

    def index_page(heading, entries):
        p(heading, "Heading 1", center=True)
        for title, number, detail in entries:
            para = p(f"{title}\t{number}", "Index Entry", bold=not detail)
            if detail:
                para.paragraph_format.left_indent = Mm(8)
            para.paragraph_format.tab_stops.add_tab_stop(
                Mm(CONTENT_MM), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)

    def caption_entries(items, prefix):
        return [(f"{prefix} {idx} {label}", marker_pages[marker], False)
                for marker, entries in items.items() for idx, label in entries]

    inserts = {
        "architecture": lambda: figure("architecture", HERE / "architecture.png", 110),
        "modules": modules,
        "hardware": hardware,
        "software": software,
        "input": lambda: sample_input(control),
        "outputs": lambda: sample_outputs(control, args.screenshot),
        "dataset": lambda: dataset(data["totals"]),
        "results": lambda: results(data["totals"], data["recordings"]),
        "verification": lambda: verification(checks),
    }

    def chapter(number, title, heading, lines):
        if title:
            p(f"Chapter {number}", "Heading 3")
            p(title, "Heading 1", center=True)
        render_body(["#" + heading, *lines], inserts)

    add(lambda: cover(args.logo))
    add(certificate)
    add(declaration)
    add(lambda: index_page("TABLE OF CONTENTS", contents))
    add(lambda: index_page("LIST OF FIGURES", caption_entries(FIGURES, "Fig.")))
    add(lambda: index_page("LIST OF TABLES", caption_entries(TABLES, "Table")))
    add(lambda: abstract(data["totals"]), "Abstract")
    for n, title, heading, lines in chapter_pages():
        chapter_title = f"Chapter {n} {title}" if title else None
        sections = [heading, *(line[1:] for line in lines if line.startswith("#"))]
        markers = [line[1:] for line in lines if line.startswith("!")]
        add(lambda n=n, t=title, h=heading, ls=lines: chapter(n, t, h, ls),
            chapter_title, sections, markers)
        if n == 2:
            add(survey, markers=("survey",), span=args.survey_pages)

    refs = [(f'{author}, “{title},” {source}', url) for author, title, source, url, *_ in LITERATURE]
    refs.extend(TECHNICAL)
    for offset in range(0, len(refs), 13):
        def ref_page(offset=offset):
            if offset == 0:
                p("References", "Heading 1", center=True)
            for i, (text, url) in enumerate(refs[offset:offset + 13], start=offset + 1):
                refer(i, text, url)
        add(ref_page, "References" if offset == 0 else None)

    for i, render in enumerate(pages):
        paragraph_count = len(doc.paragraphs)
        render()
        if i:
            doc.paragraphs[paragraph_count].paragraph_format.page_break_before = True
    doc.save(args.output)
    print(f"Expected {next_page - 1} pages with a {args.survey_pages}-page survey table.")
    for label, number, detail in contents:
        if not detail:
            print(number, label)
    print(marker_pages)


if __name__ == "__main__":
    main()
