import re
from fpdf import FPDF
from fpdf.enums import XPos, YPos
from pathlib import Path

# Setup paths
DOCS_DIR = Path(__file__).resolve().parent
MD_PATH = DOCS_DIR / "GDI_Documentation.md"
PDF_PATH = DOCS_DIR / "GDI_Documentation.pdf"

def sanitize_text(s):
    if not s:
        return ""
    # Map common unsupported Unicode characters to standard latin-1 equivalents
    replacements = {
        "—": "-",
        "–": "-",
        "•": "*",
        "’": "'",
        "‘": "'",
        "”": '"',
        "“": '"',
        "✔": "[ok]",
        "🛠": "",
        "📈": "",
        "🎓": "",
        "🚴": "",
        "🚲": "",
        "🏢": "",
        "🗄": "",
        "📦": "",
        "💻": "",
        "🔒": "",
        "⚡": "",
        "🤖": "",
        "•": "*",
    }
    for k, v in replacements.items():
        s = s.replace(k, v)
    # Ensure it fits within latin-1 range to avoid FPDF encoding exceptions
    return s.encode("latin-1", errors="replace").decode("latin-1")

class GDIReportPDF(FPDF):
    def header(self):
        if self.page_no() > 1:
            self.set_font("helvetica", "I", 9)
            self.set_text_color(69, 123, 157) # Steel blue
            header_text = sanitize_text("Hannover Urban Data Platform - Technical Documentation")
            self.cell(0, 10, header_text, border="B", align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            self.ln(5)

    def footer(self):
        self.set_y(-15)
        self.set_font("helvetica", "I", 8)
        self.set_text_color(100, 100, 100)
        self.cell(0, 10, f"Page {self.page_no()} of {{nb}}", align="C")

def convert_md_to_pdf(md_path, pdf_path):
    print("Reading markdown documentation...")
    content = md_path.read_text(encoding="utf-8")
    lines = content.split("\n")

    # Initialize FPDF
    pdf = GDIReportPDF(orientation="P", unit="mm", format="A4")
    pdf.set_margins(left=20, top=20, right=20)
    pdf.alias_nb_pages()
    pdf.add_page()
    
    # Title Page
    pdf.ln(25)
    pdf.set_font("helvetica", "B", 26)
    pdf.set_text_color(29, 53, 87) # Dark Blue
    pdf.cell(0, 15, sanitize_text("Hannover Urban Data Platform"), align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    
    pdf.set_font("helvetica", "B", 18)
    pdf.set_text_color(69, 123, 157) # Steel Blue
    pdf.cell(0, 10, sanitize_text("Geodata Infrastructure (GDI) & Stack Documentation"), align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    
    pdf.ln(10)
    pdf.set_draw_color(69, 123, 157)
    pdf.set_line_width(1)
    pdf.line(40, pdf.get_y(), 170, pdf.get_y())
    
    pdf.ln(30)
    pdf.set_font("helvetica", "", 12)
    pdf.set_text_color(50, 50, 50)
    pdf.cell(0, 8, sanitize_text("Author: Urban Data Platform Engineering Team"), align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.cell(0, 8, sanitize_text("Date: July 2026"), align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.cell(0, 8, sanitize_text("Version: 1.0 (Production Setup)"), align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    
    pdf.ln(35)
    pdf.set_font("helvetica", "I", 10)
    pdf.set_text_color(120, 120, 120)
    intro_txt = sanitize_text(
        "This technical document details the design, data ingestion, database management, "
        "and visualization services for the City of Hannover's municipal geospatial platform. "
        "The system is powered by PostGIS, GeoServer, FastAPI, Leaflet, and Chart.js."
    )
    pdf.multi_cell(0, 6, intro_txt, align="C")
    
    # Start body pages
    pdf.add_page()
    pdf.set_text_color(34, 34, 34)

    in_code_block = False
    code_lines = []
    
    in_table = False
    table_headers = []
    table_rows = []

    for line in lines:
        stripped = line.strip()
        
        # Code block toggle
        if stripped.startswith("```"):
            if in_code_block:
                in_code_block = False
                # Print code block
                pdf.set_font("courier", "", 9.5)
                pdf.set_fill_color(240, 240, 240)
                pdf.set_text_color(50, 50, 50)
                
                code_text = sanitize_text("\n".join(code_lines))
                pdf.multi_cell(0, 5, code_text, border=1, fill=True)
                pdf.ln(4)
                code_lines = []
            else:
                in_code_block = True
            continue

        if in_code_block:
            code_lines.append(line)
            continue
            
        # Table rows parsing
        if stripped.startswith("|") and stripped.endswith("|"):
            in_table = True
            cols = [c.strip() for c in stripped.split("|")[1:-1]]
            if not table_headers:
                table_headers = [sanitize_text(c) for c in cols]
            elif all(c.startswith("-") or c == "" for c in cols):
                continue
            else:
                table_rows.append([sanitize_text(c) for c in cols])
            continue
        elif in_table:
            # End of table
            in_table = False
            pdf.set_font("helvetica", "B", 9)
            pdf.set_fill_color(29, 53, 87)
            pdf.set_text_color(255, 255, 255)
            
            col_width = 170.0 / len(table_headers)
            for h in table_headers:
                pdf.cell(col_width, 8, h, border=1, align="C", fill=True)
            pdf.ln()
            
            pdf.set_font("helvetica", "", 9)
            pdf.set_text_color(34, 34, 34)
            fill_toggle = False
            for row in table_rows:
                pdf.set_fill_color(245, 247, 250) if fill_toggle else pdf.set_fill_color(255, 255, 255)
                for col in row:
                    pdf.cell(col_width, 8, col, border=1, fill=True)
                pdf.ln()
                fill_toggle = not fill_toggle
            
            pdf.ln(5)
            table_headers = []
            table_rows = []
            
        # Page break before major sections (headings starting with "## [Number]")
        if stripped.startswith("## ") and re.match(r"^## \d+\.", stripped):
            pdf.add_page()
            
        # Headers
        if stripped.startswith("# "):
            title = sanitize_text(stripped[2:])
            pdf.set_font("helvetica", "B", 20)
            pdf.set_text_color(29, 53, 87)
            pdf.cell(0, 12, title, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.ln(3)
        elif stripped.startswith("## "):
            h1 = sanitize_text(stripped[3:])
            pdf.set_font("helvetica", "B", 14)
            pdf.set_text_color(69, 123, 157)
            pdf.cell(0, 10, h1, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.ln(2)
        elif stripped.startswith("### "):
            h2 = sanitize_text(stripped[4:])
            pdf.set_font("helvetica", "B", 11)
            pdf.set_text_color(29, 53, 87)
            pdf.cell(0, 8, h2, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.ln(1)
        # Bullet list items
        elif stripped.startswith("* ") or stripped.startswith("- "):
            bullet_txt = sanitize_text(stripped[2:])
            pdf.set_font("helvetica", "", 10)
            pdf.set_text_color(34, 34, 34)
            pdf.write(6, " - ")
            
            parts = bullet_txt.split("**")
            for idx, part in enumerate(parts):
                if idx % 2 == 1:
                    pdf.set_font("helvetica", "B", 10)
                else:
                    pdf.set_font("helvetica", "", 10)
                pdf.write(6, part)
            pdf.ln()
        # Horizontal rules
        elif stripped == "---":
            pdf.ln(2)
            pdf.set_draw_color(220, 220, 220)
            pdf.line(20, pdf.get_y(), 190, pdf.get_y())
            pdf.ln(4)
        # Paragraphs
        elif stripped != "":
            pdf.set_font("helvetica", "", 10)
            pdf.set_text_color(34, 34, 34)
            
            parts = sanitize_text(stripped).split("**")
            for idx, part in enumerate(parts):
                if idx % 2 == 1:
                    pdf.set_font("helvetica", "B", 10)
                else:
                    pdf.set_font("helvetica", "", 10)
                pdf.write(6, part)
            pdf.ln()
            pdf.ln(3)

    print(f"Generating PDF output at: {pdf_path}...")
    pdf.output(str(pdf_path))
    print("PDF Generation complete!")

if __name__ == "__main__":
    convert_md_to_pdf(MD_PATH, PDF_PATH)
