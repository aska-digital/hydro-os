#!/usr/bin/python3 -I
"""Write the office templates in desktop/templates: files/make-templates.py [FOLDER]

Each one is a plain LibreOffice document. The grey <fields> are placeholders:
click one and type over it. Change the wording below and run this again.
"""
import os
import re
import sys
import zipfile
from xml.sax.saxutils import escape

# A page is a title, the facts at the top, then sections. A section is a heading and either
# None (room to write), a number of lines, boxes to tick, ("table", headings, empty rows), or running text with <fields>.
PAGES = {
    "Letter": ("Letter", [], [("", """<Your company>


<Date>

<Name>
<Address>

Job: <Job name and number>
Subject: <What it is about>

Dear <Name>,

<Write here>

Sincerely,



<Your name>""")]),
    "Transmittal": ("Transmittal", ["Job", "Transmittal number", "Date", "To", "From", "Sent by"], [
        ("What is enclosed", ("table", ["Copies", "Number", "Revision", "Description"], 6)),
        ("Sent for", ["Approval", "Review and comment", "Your use", "Your records", "As you asked"]),
        ("Notes", 4),
        ("Received by", ("table", ["Name", "Signature", "Date"], 1)),
    ]),
    "Request for information (RFI)": ("Request for information", ["Job", "RFI number", "Date", "To", "From", "Answer needed by"], [
        ("Where", ("table", ["Drawing", "Detail or grid", "Specification section"], 1)),
        ("Question", 6),
        ("What we suggest", 4),
        ("Effect on the work", ["No change", "Cost may change", "Time may change", "Not known yet"]),
        ("Answer", 6),
        ("Answered by", ("table", ["Name", "Signature", "Date"], 1)),
    ]),
    "Submittal cover": ("Submittal", ["Job", "Submittal number", "Revision", "Date", "Specification section", "Supplier or maker"], [
        ("What is submitted", ("table", ["Item", "Product or drawing", "Where it goes in the work"], 5)),
        ("Does anything differ from the contract documents?", ["No", "Yes, as described here:"]),
        ("", 2),
        ("Checked before sending", ("table", ["Name", "Signature", "Date"], 1)),
        ("Reviewer's answer", ["Accepted", "Accepted with the notes made", "Correct and send again", "Not accepted"]),
        ("Reviewer's notes", 3),
        ("Reviewed by", ("table", ["Name", "Signature", "Date"], 1)),
    ]),
    "Calculation cover": ("Calculation", ["Job", "Calculation number", "Revision", "Date", "Subject", "Number of sheets"], [
        ("Purpose", 2),
        ("Codes and references", 3),
        ("Loads, materials and assumptions", 4),
        ("Result", 3),
        ("Still to be confirmed", 2),
        ("Revisions", ("table", ["Revision", "Date", "What changed", "Prepared by", "Checked by"], 3)),
        ("Status", ["Preliminary, not for construction", "Checked", "Issued for construction"]),
    ]),
    "Site visit report": ("Site visit report", ["Job", "Visit number", "Date", "Time on site", "Weather", "Written by"], [
        ("Who was there", 2),
        ("Reason for the visit", 2),
        ("What was seen", ("table", ["Number", "Place", "What was seen", "Photos"], 6)),
        ("What was agreed or needs doing", ("table", ["Action", "Who", "By when"], 4)),
        ("Next visit", 1),
    ]),
}

# How wide a column is, in shares of its table; 2 unless named here.
WIDTHS = {"Copies": 1, "Number": 1, "Revision": 1, "Item": 1, "Photos": 1, "Description": 5, "What was seen": 5, "Action": 5, "What changed": 4,
          "Product or drawing": 4, "Where it goes in the work": 4}

NAMES = " ".join(f'xmlns:{p}="urn:oasis:names:tc:opendocument:xmlns:{n}:1.0"' for p, n in
                 {"office": "office", "style": "style", "text": "text", "table": "table", "fo": "xsl-fo-compatible"}.items())
HEAD = '<?xml version="1.0" encoding="UTF-8"?>\n'

STYLES = HEAD + f'''<office:document-styles {NAMES} office:version="1.3"><office:styles>
<style:default-style style:family="paragraph"><style:text-properties style:font-name="Liberation Sans" fo:font-family="'Liberation Sans'" fo:font-size="10.5pt" fo:language="en" fo:country="US"/></style:default-style>
<style:style style:name="Standard" style:family="paragraph" style:class="text"/>
<style:style style:name="Title" style:family="paragraph" style:parent-style-name="Standard"><style:paragraph-properties fo:margin-bottom="0.12in"/><style:text-properties fo:font-size="20pt" fo:font-weight="bold"/></style:style>
<style:style style:name="Heading_20_1" style:display-name="Heading 1" style:family="paragraph" style:parent-style-name="Standard" style:next-style-name="Standard" style:default-outline-level="1"><style:paragraph-properties fo:margin-top="0.13in" fo:margin-bottom="0.04in" fo:keep-with-next="always"/><style:text-properties fo:font-weight="bold"/></style:style>
<style:style style:name="Label" style:family="paragraph" style:parent-style-name="Standard"><style:text-properties fo:color="#555555" fo:font-size="9pt"/></style:style>
<style:style style:name="Footer" style:family="paragraph" style:parent-style-name="Label"/>
</office:styles><office:automatic-styles><style:page-layout style:name="Letter"><style:page-layout-properties fo:page-width="8.5in" fo:page-height="11in" fo:margin="0.8in"/><style:footer-style/></style:page-layout></office:automatic-styles>
<office:master-styles><style:master-page style:name="Standard" style:page-layout-name="Letter"><style:footer><text:p text:style-name="Footer">@TITLE@, page <text:page-number text:select-page="current">1</text:page-number> of <text:page-count>1</text:page-count></text:p></style:footer></style:master-page></office:master-styles></office:document-styles>'''

CONTENT = HEAD + f'''<office:document-content {NAMES} office:version="1.3"><office:automatic-styles>
<style:style style:name="Wide" style:family="table"><style:table-properties style:width="6.9in" table:align="left"/></style:style>
<style:style style:name="Cell" style:family="table-cell"><style:table-cell-properties fo:border="0.5pt solid #999999" fo:padding="0.04in"/></style:style>
@COLUMNS@
</office:automatic-styles><office:body><office:text>@BODY@</office:text></office:body></office:document-content>'''

MANIFEST = HEAD + '''<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.3">
<manifest:file-entry manifest:full-path="/" manifest:media-type="application/vnd.oasis.opendocument.text"/>
<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>
<manifest:file-entry manifest:full-path="styles.xml" manifest:media-type="text/xml"/></manifest:manifest>'''


def line(text="", style="Standard"):
    return f'<text:p text:style-name="{style}">{text}</text:p>'


def field(name):
    return f'<text:placeholder text:placeholder-type="text">&lt;{escape(name)}&gt;</text:placeholder>'


def table(rows, headings=("", "", "")):
    shares = [WIDTHS.get(h, 2) for h in headings]
    columns = "".join(f'<table:table-column table:style-name="W{690 * s // sum(shares)}"/>' for s in shares)  # in hundredths of an inch
    cells = lambda row: "".join(f'<table:table-cell table:style-name="Cell" office:value-type="string">{c}</table:table-cell>' for c in row)
    return ('<table:table table:style-name="Wide">' + columns
            + "".join(f"<table:table-row>{cells(row)}</table:table-row>" for row in rows) + "</table:table>")


def content(title, facts, sections):
    facts = [line(escape(f), "Label") + line(field(f)) for f in facts]
    out = [line(escape(title), "Title"), table([facts[i:i + 3] for i in range(0, len(facts), 3)])] if facts else []
    for heading, what in sections:
        if heading:
            out.append(f'<text:h text:style-name="Heading_20_1" text:outline-level="1">{escape(heading)}</text:h>')
        if isinstance(what, int):
            out += [line()] * what
        elif isinstance(what, str):
            out += [line(re.sub("<(.+?)>", lambda m: field(m[1]), text)) for text in what.split("\n")]
        elif isinstance(what, tuple):
            _, headings, empty = what
            out.append(table([[line(escape(h), "Label") for h in headings], *[[line()] * len(headings)] * empty], headings))
        else:
            out += [line("☐ " + escape(choice)) for choice in what]
    out = "".join(out)
    columns = "".join(f'<style:style style:name="W{w}" style:family="table-column"><style:table-column-properties style:column-width="{int(w) / 100}in"/></style:style>'
                      for w in sorted(set(re.findall(r'"W(\d+)"', out))))
    return CONTENT.replace("@COLUMNS@", columns).replace("@BODY@", out)


def main(folder):
    for name, (title, facts, sections) in PAGES.items():
        with zipfile.ZipFile(os.path.join(folder, name + ".odt"), "w") as z:
            for path, text in (("mimetype", "application/vnd.oasis.opendocument.text"), ("content.xml", content(title, facts, sections)),
                               ("styles.xml", STYLES.replace("@TITLE@", escape(title))), ("META-INF/manifest.xml", MANIFEST)):
                entry = zipfile.ZipInfo(path)  # a fixed date: the same words give the same file
                entry.compress_type = zipfile.ZIP_STORED if path == "mimetype" else zipfile.ZIP_DEFLATED
                z.writestr(entry, text)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.realpath(__file__)), "../templates"))
