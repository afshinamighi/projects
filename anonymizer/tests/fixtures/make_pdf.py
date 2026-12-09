"""Builds hard-case PDF fixtures with PyMuPDF (fictional data)."""
import sys
import pymupdf

out = sys.argv[1]
doc = pymupdf.open()

# Page 1: two columns, a name wrapping over two lines, invisible text, form field, link, annotation
p = doc.new_page(width=595, height=842)
p.insert_text((50, 60), "Projectverslag", fontsize=18)
left = pymupdf.Rect(50, 90, 280, 300)
right = pymupdf.Rect(315, 90, 545, 300)
p.insert_textbox(left, "Het onderzoek wordt geleid door Annemarie Visser uit Groningen. "
                 "Zij is bereikbaar via annemarie.visser@example.nl of 06-98765432.", fontsize=11)
# Narrow box so the name wraps: "Willem" | "Hendriks"
p.insert_textbox(pymupdf.Rect(315, 90, 372, 300), "Contact: Willem Hendriks", fontsize=11)
p.insert_textbox(pymupdf.Rect(390, 90, 545, 300), "Rekening NL91ABNA0417164300 op naam van de stichting.", fontsize=11)
# Invisible text (like an OCR layer): render_mode=3
p.insert_text((50, 330), "Verborgen: BSN 123456782", fontsize=11, render_mode=3)
p.insert_text((50, 360), "Neem contact op:", fontsize=11)
p.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(50, 365, 250, 380), "uri": "mailto:annemarie.visser@example.nl"})
p.insert_text((50, 378), "e-mail Annemarie", fontsize=11, color=(0, 0, 1))
w = pymupdf.Widget()
w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
w.field_name = "naam_aanvrager"
w.field_value = "Annemarie Visser"
w.rect = pymupdf.Rect(50, 400, 300, 420)
p.add_widget(w)
annot = p.add_text_annot((400, 400), "Vraag Willem Hendriks om akkoord.")
annot.set_info(title="Pieter Jansen")
annot.update()
# Line art next to text must survive
p.draw_rect(pymupdf.Rect(48, 85, 547, 305), color=(0.6, 0.6, 0.6))

# Page 2: rotated page with a name
p2 = doc.new_page(width=595, height=842)
p2.insert_text((50, 80), "Bijlage: verklaring van Annemarie Visser, Groningen.", fontsize=12)
p2.set_rotation(90)

# Page 3: "scanned" page = image only
src = pymupdf.open()
sp = src.new_page(width=595, height=842)
sp.insert_text((50, 80), "Gescand formulier van Willem Hendriks", fontsize=16)
pix = sp.get_pixmap(dpi=40)
p3 = doc.new_page(width=595, height=842)
p3.insert_image(p3.rect, pixmap=pix)

doc.set_toc([[1, "Projectverslag Annemarie Visser", 1], [1, "Bijlage", 2], [1, "Formulier", 3]])
doc.set_metadata({"title": "Verslag Annemarie Visser", "author": "Pieter Jansen", "subject": "Project Groningen",
                  "keywords": "Visser", "creator": "Pieter Jansen", "producer": "test"})
doc.set_xml_metadata('<?xpacket begin=""?><x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"><rdf:Description xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:creator>Pieter Jansen</dc:creator></rdf:Description></rdf:RDF></x:xmpmeta><?xpacket end="w"?>')
doc.embfile_add("contacten.txt", b"Annemarie Visser, 06-98765432", desc="contactlijst")
doc.set_page_labels([])
# Document JavaScript
doc.xref_set_key(doc.pdf_catalog(), "OpenAction", "<</S/JavaScript/JS(app.alert('Annemarie'))>>")
doc.save(out, garbage=3)
enc = pymupdf.open(out)
enc.save(out.replace(".pdf", "_beveiligd.pdf"), encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="geheim", owner_pw="geheim")
print("ok")
