#!/usr/bin/env python3
"""Build the Tamadoo static site into docs/ from the tamadoo_store git branches.

Python 3 standard library only. If Pillow is importable, screenshots are
converted to WebP and the site draws its own module pictures (share.py); without
it the original files are copied and the store banner is used.
"""
import argparse
import ast
import datetime
import hashlib
import html
import io
import json
import os
import re
import shutil
import subprocess
import sys
from html.parser import HTMLParser

SITE_URL = "https://tamadoo-odoo.github.io/"
SUPPORT_EMAIL = "tama.odoo@gmail.com"
YOUTUBE_URL = "https://www.youtube.com/@tamadoo-odoo"
STORE_URL = "https://apps.odoo.com/apps/modules/{series}/{module}"
VENDOR_URL = "https://apps.odoo.com/apps/modules/browse?author=Tamadoo"
SERIES = ["20.0", "19.0", "18.0", "17.0", "16.0"]
SOURCE_ORDER = ["20.0", "19.0", "18.0", "17.0", "16.0"]
MAX_IMG_WIDTH = 1600

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_STORE = os.path.join(os.path.dirname(ROOT), "tamadoo_store")
DEFAULT_STATUS = os.path.join(os.path.dirname(ROOT), "tasks", "store_audit", "store_status.json")
CACHE = os.path.join(HERE, ".cache")

try:
    from PIL import Image
except ImportError:
    Image = None

import share

CATEGORIES = [
    ("pos", "Point of Sale", "POS add-ons for Odoo: payments, cashier control, reports, restaurant and retail tools."),
    ("sales", "Sales, CRM & Purchase", "Odoo add-ons for quotations, commissions, targets, discounts, CRM and purchasing."),
    ("inventory", "Inventory & Manufacturing", "Odoo add-ons for stock cards, stock valuation, delivery proof, assets and manufacturing cost."),
    ("accounting", "Accounting & Finance", "Odoo add-ons for financial reports, bank statements, invoice numbering and Indonesian accounting needs."),
    ("hr", "HR & Payroll", "Odoo add-ons for Indonesian payroll, leave, attendance, field tracking and recruitment tests."),
    ("website", "Website & eCommerce", "Odoo add-ons for the website shop: filters, brands, stock display and WhatsApp contact."),
    ("tools", "Productivity & Tools", "Odoo add-ons for backups, approvals, printing, menus, access and team knowledge."),
]
CAT_BY_KEY = {c[0]: c for c in CATEGORIES}

FEATURED = [
    "tamadoo_payroll_id", "tamadoo_pos_qris_payment", "tamadoo_sales_commission",
    "tamadoo_financial_reports_xlsx", "tamadoo_stock_card", "tamadoo_approval_engine",
    "tamadoo_attendance_geofence", "tamadoo_database_backup",
]

INDONESIA = [
    "tamadoo_terbilang_idr", "tamadoo_terbilang_idr_sale", "tamadoo_terbilang_idr_purchase",
    "tamadoo_kwitansi",
    "tamadoo_sequence_roman_month", "tamadoo_sequence_roman_month_account",
    "tamadoo_bank_statement_import_id", "tamadoo_pos_qris_payment",
    "tamadoo_payroll_id", "tamadoo_leave_id", "tamadoo_ess_leave_id", "tamadoo_ess_payslip",
    "tamadoo_hr_letter_id",
]

COLLECTIONS = [
    ("free", "Free apps", "Free Odoo apps",
     "Free apps for Odoo 16 to 20, Community and Enterprise: database backup, hide menus and "
     "buttons, prevent negative stock, PDF preview and more. Each one is downloaded from the "
     "official Odoo Apps Store."),
    ("videos", "Setup videos", "Setup videos for Odoo apps",
     "Short screen recordings that show each app being set up and used in Odoo, step by step, "
     "with demo data. Open an app to watch its video."),
    ("indonesia", "Indonesia", "Odoo apps for Indonesia",
     "Odoo add-ons for Indonesian companies: terbilang on invoices and orders, kwitansi, Roman-month "
     "document numbers, bank statement (mutasi rekening) import for BCA, Mandiri, BRI, BNI and "
     "CIMB Niaga, QRIS at the Point of Sale, statutory leave with cuti bersama, payroll with "
     "PPh 21 and BPJS, and HR letters such as Surat Keterangan Kerja and Paklaring."),
    ("designs", "Designs", "Design modules for Odoo",
     "Ready-made designs for what Odoo prints, sends and shows: invoice and quotation PDFs, "
     "e-mails, the login page, product labels, certificates, kwitansi, Indonesian HR letters and "
     "employee ID cards. Each module below brings its own designs; an add-on pack puts three more "
     "in the same list and needs its module installed."),
]

# designs/: what every company prints and sends first, then by app, then the Indonesian documents;
# a module with packs that is not named here follows at the end
DESIGN_ORDER = [
    "tamadoo_document_designs", "tamadoo_email_designs", "tamadoo_login_page",
    "tamadoo_product_label_designs", "tamadoo_certificate_designs", "tamadoo_employee_badge_id",
    "tamadoo_kwitansi", "tamadoo_hr_letter_id",
]

# indonesia/documents/: modules presented as one set. A part is shown only while its first module has a
# store listing; "shot" is (module, end of the screenshot file name without the vNN_ prefix). The texts
# are HTML and state only what the store listings of the modules say.
DOC_SET = {
    "rel": "indonesia/documents/",
    "name": "Indonesian documents",
    "h1": "Indonesian business documents in Odoo",
    "desc": "Odoo add-ons for the paperwork of a company in Indonesia: invoice and quotation designs, "
            "terbilang under the total, document numbers with a Roman month, kwitansi for money received "
            "and HR letters such as Surat Keterangan Kerja and Paklaring.",
    "lead": "The modules a company in Indonesia uses for its paperwork, and how they work together: the "
            "design of invoices and quotations, terbilang under the total, document numbers with a Roman "
            "month, kwitansi for money received, and HR letters.",
    "flow_title": "From quotation to kwitansi",
    "flow": [
        (["tamadoo_document_designs"],
         "<strong>One design for every PDF.</strong> Choose a layout once in Odoo's Configure Document "
         "Layout window; quotations, sales orders, invoices, purchase orders and delivery slips are "
         "printed in it, with the company's logo, colours and font."),
        (["tamadoo_terbilang_idr"],
         "<strong>Quotation and sales order.</strong> The total is printed in Indonesian words under the "
         "total, for example <em>Terbilang: Satu juta dua ratus ribu rupiah</em>."),
        (["tamadoo_sequence_roman_month"],
         "<strong>Order numbers.</strong> Sales orders, purchase orders and transfers can be numbered "
         "with the month as a Roman numeral, like 001/SO/IX/2026."),
        (["tamadoo_terbilang_idr", "tamadoo_sequence_roman_month_account"],
         "<strong>Invoice.</strong> The invoice carries the terbilang line under its total and a number "
         "like 001/INV/XI/2026 that restarts every month."),
        (["tamadoo_kwitansi"],
         "<strong>Payment.</strong> When the customer pays, print a kwitansi from the payment or from "
         "the invoice: amount in words, its own number, signature block and a box for the materai."),
        (["tamadoo_hr_letter_id"],
         "<strong>Employees.</strong> Surat Keterangan Kerja, Paklaring, offer letters, warning letters "
         "and Surat Tugas are printed from the employee form, numbered and kept on record."),
    ],
    "flow_note": "Each module is a separate listing on the Odoo Apps Store and can be installed without "
                 "the others. Three things come in pairs: the terbilang add-ons for Sales and Purchase "
                 "need Terbilang IDR, invoice numbering needs Roman Numeral Sequence, and an add-on pack "
                 "needs the module it extends.",
    "parts": [
        {"id": "designs", "title": "The look of invoices, quotations and orders",
         "modules": ["tamadoo_document_designs"],
         "shot": ("tamadoo_document_designs", "8_five_designs"),
         "alt": "An invoice printed in the five designs Banner, Accent, Panel, Letterhead and Ink",
         "text": [
             "Invoice and Quotation Designs adds five layouts to Odoo's own Configure Document Layout "
             "window: Banner, Accent, Panel, Letterhead and Ink. They are document layouts, so one choice "
             "applies to invoices, quotations, sales orders, purchase orders, delivery slips and every "
             "other report that uses the company layout. Logo, colours, font, tagline, footer and paper "
             "format stay the standard Odoo settings, with the live preview.",
             "A design styles the header, the footer, the title, the tables and the totals. Which columns "
             "and texts a document has is not changed. This module is not specific to Indonesia; it is "
             "in this set because it decides how the documents below look.",
         ],
         "packs_text": "Five add-on packs bring three more layouts each, in a corporate, bold, elegant, "
                       "minimal or retail style:"},
        {"id": "terbilang", "title": "Terbilang under the total",
         "modules": ["tamadoo_terbilang_idr", "tamadoo_terbilang_idr_sale", "tamadoo_terbilang_idr_purchase"],
         "shot": ("tamadoo_terbilang_idr", "1_invoice"),
         "alt": "Invoice PDF with the line Terbilang: Satu juta dua ratus ribu rupiah under the total",
         "text": [
             "Terbilang IDR prints the invoice total in Indonesian words under the total of the invoice "
             "PDF, with the Indonesian rules for se- (seratus, seribu, but satu juta) and with rupiah and "
             "sen. It is printed on documents in IDR, or in every currency if you switch that on. The "
             "line can be switched off per company, and the capitalisation is your choice.",
             "Two add-ons do the same on quotations and sales orders and on requests for quotation and "
             "purchase orders. They are installed automatically when Terbilang IDR is installed together "
             "with Sales or Purchase, and follow the same settings.",
         ]},
        {"id": "numbers", "title": "Document numbers with a Roman month",
         "modules": ["tamadoo_sequence_roman_month_account", "tamadoo_sequence_roman_month"],
         "shot": ("tamadoo_sequence_roman_month_account", "2_invoices"),
         "alt": "Invoice list with numbers such as 001/INV/XI/2026 and 001/RINV/XI/2026",
         "text": [
             "Invoice Numbering with Roman Month numbers invoices, vendor bills, credit notes and journal "
             "entries like 001/INV/XI/2026. It is one option per journal: the month comes from the "
             "accounting date and the counter restarts every month. Entries that already have a number "
             "keep it.",
             "Roman Numeral Sequence adds the Roman month to Odoo's sequences, for numbers like "
             "001/SO/IX/2026 on sales orders, purchase orders, transfers and manufacturing orders. "
             "Invoices are not numbered by sequences in Odoo, which is why they have their own module; "
             "that module installs Roman Numeral Sequence with it.",
         ]},
        {"id": "kwitansi", "title": "Kwitansi for money received",
         "modules": ["tamadoo_kwitansi"],
         "shot": ("tamadoo_kwitansi", "11_five_designs"),
         "alt": "Kwitansi printed in the five designs Classic, Modern, Formal, Minimal and Compact with Stub",
         "text": [
             "Kwitansi prints an Indonesian payment receipt from a customer payment, or from a customer "
             "invoice with money received: Sudah terima dari, Uang sejumlah (the amount in words), Untuk "
             "pembayaran, the amount in figures, place and date, a signature block and an empty box for "
             "the materai. Each kwitansi gets its number at the first print and keeps it; a wrong one is "
             "cancelled with a reason and stays in the list.",
             "The amount in words is built in, in Indonesian and English, so Kwitansi does not need "
             "Terbilang IDR. The five designs (Classic, Modern, Compact with Stub, Minimal and Formal) "
             "use the logo and the document layout colours of the company.",
         ],
         "packs_text": "Five add-on packs bring three more kwitansi designs each:"},
        {"id": "letters", "title": "HR letters",
         "modules": ["tamadoo_hr_letter_id"],
         "shot": ("tamadoo_hr_letter_id", "11_letters"),
         "alt": "The five HR letters in Bahasa Indonesia and in English",
         "text": [
             "Surat HR Indonesia prints five letters from the employee form: Surat Keterangan Kerja, "
             "Surat Keterangan Pernah Bekerja (Paklaring), Surat Penawaran Kerja, Surat Peringatan SP-1 "
             "to SP-3 and Surat Tugas, each in Bahasa Indonesia or English. Every letter type has its "
             "own number with a Roman month, for example 001/SKK/HRD/I/2027, and each issued letter is "
             "kept with its number, its data and the PDF.",
             "The letterhead is a kop surat built from the company data, the company's own document "
             "layout, or none for pre-printed paper. The module has its own numbering and does not read "
             "payroll: amounts in a letter are typed when it is issued.",
         ],
         "packs_text": "Five add-on packs bring three more letters each:"},
    ],
}
SET_MODULES = [m for part in DOC_SET["parts"] for m in part["modules"]]

PACK_RE = re.compile(r"_pack_(\d+)$")


def link_packs(mods):
    """A module named *_pack_N that depends on another module of the site is a pack of that module."""
    by_name = {x["module"]: x for x in mods}
    for x in mods:
        x["base"], x["packs"] = None, []
    for x in mods:
        if PACK_RE.search(x["module"]):
            base = next((by_name[d] for d in x["manifest"].get("depends", []) if d in by_name), None)
            if base is not None:
                x["base"] = base
                base["packs"].append(x)
    for x in mods:
        x["packs"].sort(key=lambda y: int(PACK_RE.search(y["module"]).group(1)))


def category_key(odoo_category):
    top = (odoo_category or "").split("/")[0].strip().lower()
    if top == "point of sale":
        return "pos"
    if top in ("sales", "purchase", "crm"):
        return "sales"
    if top in ("inventory", "manufacturing"):
        return "inventory"
    if top == "accounting":
        return "accounting"
    if top == "human resources":
        return "hr"
    if top == "website":
        return "website"
    return "tools"


# ---------------------------------------------------------------- git access

class Repo:
    def __init__(self, path):
        self.path = path

    def git(self, *args, binary=False):
        out = subprocess.check_output(["git", "-C", self.path, *args])
        return out if binary else out.decode("utf-8")

    def branches(self):
        names = self.git("for-each-ref", "--format=%(refname:short)", "refs/heads").split()
        return [s for s in SERIES if s in names]

    def tree(self, series):
        """Return {path: blob_sha} for every file of the branch."""
        files = {}
        for line in self.git("ls-tree", "-r", series).splitlines():
            meta, path = line.split("\t", 1)
            files[path] = meta.split()[2]
        return files

    def blob(self, sha):
        return self.git("cat-file", "blob", sha, binary=True)

    def last_date(self, series, module):
        return self.git("log", "-1", "--format=%cs", series, "--", module).strip()


# ---------------------------------------------------------------- sanitiser

VOID = {"img", "br", "hr", "meta", "link", "input", "source", "col", "wbr"}
DROP_WITH_CONTENT = {"script", "style", "iframe", "object", "embed", "form", "button",
                     "select", "textarea", "svg", "noscript", "template", "head", "title"}
KEEP = {"h2", "h3", "h4", "h5", "p", "ul", "ol", "li", "strong", "b", "em", "i", "code",
        "pre", "br", "table", "thead", "tbody", "tr", "th", "td", "img", "a", "div",
        "blockquote", "small", "sup", "sub", "dl", "dt", "dd", "figure", "figcaption"}
BLOCK = {"h1", "h2", "h3", "h4", "h5", "h6", "p", "ul", "ol", "table", "img", "pre",
         "blockquote", "div", "section", "figure"}
MAP = {"section": "div", "article": "div", "header": "div", "footer": "div", "h5": "h4",
       "h6": "h4", "u": "em", "tt": "code", "center": "div", "font": None, "span": None}


class Node:
    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag, attrs=None, parent=None):
        self.tag = tag
        self.attrs = dict(attrs or {})
        self.children = []
        self.parent = parent

    def text(self):
        parts = []
        for c in self.children:
            parts.append(c if isinstance(c, str) else c.text())
        return "".join(parts)

    def has_desc(self, tags):
        for c in self.children:
            if isinstance(c, Node) and (c.tag in tags or c.has_desc(tags)):
                return True
        return False


class TreeBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("root")
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        node = Node(tag, [(k, v or "") for k, v in attrs], self.cur)
        self.cur.children.append(node)
        if tag not in VOID:
            self.cur = node

    def handle_startendtag(self, tag, attrs):
        self.cur.children.append(Node(tag, [(k, v or "") for k, v in attrs], self.cur))

    def handle_endtag(self, tag):
        n = self.cur
        while n is not self.root and n.tag != tag:
            n = n.parent
        if n is not self.root:
            self.cur = n.parent

    def handle_data(self, data):
        self.cur.children.append(data)


BADGE_RE = re.compile(r"background", re.I)
HIDDEN_RE = re.compile(r"display\s*:\s*none", re.I)


VENDOR_LLM_RE = re.compile(r"Gemini\s*(?:/|or)\s*[A-Z][a-z]+")


ODOO_VERSION_RE = r"\bOdoo %s(?:\.0)?(?!\.?\d)"


def text_nodes(node):
    for c in node.children:
        if isinstance(c, str):
            yield c
        else:
            yield from text_nodes(c)


# headings and links keep their version: what follows a heading, or the page a link opens, is from one series
AS_WRITTEN = {"h1", "h2", "h3", "h4", "h5", "h6", "a"}


def version_neutral(repo, mod, trees):
    """Return a function for the text of a listing: "Odoo 20" becomes "Odoo 16-20" in a sentence that
    every other series of the module has too, each with its own number. Other sentences are not touched,
    nor is a line that ends with a colon (it introduces a list that can differ per series)."""
    others = [s for s in mod["series"] if s != mod["source"]]
    if not others:
        return None
    src_re = re.compile(ODOO_VERSION_RE % int(float(mod["source"])))
    path = "%s/static/description/index.html" % mod["module"]
    known = []
    for s in others:
        sha = trees[s].get(path)
        if not sha:
            return None
        tb = TreeBuilder()
        tb.feed(repo.blob(sha).decode("utf-8", "replace"))
        tb.close()
        own_re = re.compile(ODOO_VERSION_RE % int(float(s)))
        known.append({own_re.sub("Odoo NN", " ".join(t.split())) for t in text_nodes(tb.root)})
    label = " and ".join(mod["versions"].rsplit(", ", 1))

    def neutral(text):
        if not src_re.search(text) or text.rstrip().endswith(":"):
            return text
        key = src_re.sub("Odoo NN", " ".join(text.split()))
        if all(key in k for k in known):
            mod["neutral"] = mod.get("neutral", 0) + 1
            return src_re.sub("Odoo " + label, text)
        return text
    return neutral


class DescriptionCleaner:
    """Turns a store index.html into plain, layout-safe HTML."""

    def __init__(self, resolve_img, neutral=None):
        self.resolve_img = resolve_img
        self.neutral = neutral
        self.as_written = 0
        self.dropped_images = []

    def clean(self, source):
        source = VENDOR_LLM_RE.sub("Gemini", source)
        tb = TreeBuilder()
        tb.feed(source)
        tb.close()
        return self.render(tb.root).strip()

    def render(self, node):
        return "".join(self.render_child(c) for c in node.children)

    def render_child(self, c):
        if isinstance(c, str):
            return html.escape(self.neutral(c) if self.neutral and not self.as_written else c, quote=False)
        if c.tag not in AS_WRITTEN:
            return self.render_node(c)
        self.as_written += 1
        try:
            return self.render_node(c)
        finally:
            self.as_written -= 1

    def render_node(self, c):
        tag = c.tag
        style = c.attrs.get("style", "")
        if tag in DROP_WITH_CONTENT or tag == "h1" or HIDDEN_RE.search(style):
            return ""
        txt = " ".join(c.text().split())
        if tag in ("span", "div") and BADGE_RE.search(style) and len(txt) < 40 \
                and not c.has_desc(BLOCK | {"p", "li"}):
            return ""
        if tag == "i" and not txt:
            return ""
        if tag == "img":
            return self.render_img(c)
        if tag == "a":
            inner = self.render(c)
            href = c.attrs.get("href", "")
            if re.match(r"^(https?:|mailto:)", href):
                return '<a href="%s" rel="nofollow noopener">%s</a>' % (html.escape(href), inner)
            return inner
        tag = MAP.get(tag, tag)
        inner = self.render(c)
        if tag is None or tag not in KEEP:
            return inner
        if tag == "br":
            return "<br>"
        if tag in ("div", "p", "li", "td", "th", "strong", "b", "em", "i", "code") and not inner.strip():
            return ""
        attrs = ""
        if tag in ("td", "th"):
            for k in ("colspan", "rowspan"):
                if c.attrs.get(k, "").isdigit():
                    attrs += ' %s="%s"' % (k, c.attrs[k])
        if tag == "table":
            return '<div class="table-wrap"><table>%s</table></div>' % inner
        return "<%s%s>%s</%s>" % (tag, attrs, inner, tag)

    def render_img(self, c):
        src = c.attrs.get("src", "")
        found = self.resolve_img(src)
        if not found:
            self.dropped_images.append(src)
            return ""
        url, w, h = found
        alt = c.attrs.get("alt") or c.attrs.get("title") or ""
        if not alt:
            stem = os.path.splitext(os.path.basename(src))[0]
            alt = re.sub(r"^(v\d+_)?\d+[_-]?", "", stem).replace("_", " ").replace("-", " ").strip()
            alt = (alt[:1].upper() + alt[1:]) if alt else "Screenshot"
        size = ' width="%d" height="%d"' % (w, h) if w else ""
        return '<img src="%s" alt="%s"%s loading="lazy" decoding="async">' % (
            html.escape(url), html.escape(alt), size)


# ---------------------------------------------------------------- images

def convert_image(data, kind):
    """Return (bytes, ext, width, height). kind: 'shot' or 'banner'."""
    if Image is None:
        return data, None, 0, 0
    im = Image.open(io.BytesIO(data))
    im.load()
    if getattr(im, "is_animated", False):
        return data, None, im.width, im.height
    if im.width > MAX_IMG_WIDTH:
        im = im.resize((MAX_IMG_WIDTH, round(im.height * MAX_IMG_WIDTH / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    if kind == "banner":
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, (255, 255, 255))
            bg.paste(im, mask=im.split()[3])
            im = bg
        else:
            im = im.convert("RGB")
        im.save(buf, "JPEG", quality=86, optimize=True, progressive=True)
        return buf.getvalue(), ".jpg", im.width, im.height
    if im.mode not in ("RGB", "RGBA"):
        im = im.convert("RGBA")
    im.save(buf, "WEBP", quality=80, method=4)
    return buf.getvalue(), ".webp", im.width, im.height


class ImageStore:
    def __init__(self, repo, docs):
        self.repo = repo
        self.docs = docs
        self.count = 0
        self.first = {}
        os.makedirs(CACHE, exist_ok=True)

    def put(self, module, src_path, sha, kind):
        """Write the image for blob sha; return (relative path from docs, w, h)."""
        stem, ext = os.path.splitext(os.path.basename(src_path))
        stem = re.sub(r"[^A-Za-z0-9_.-]", "-", stem)
        tag = "pil" if Image else "raw"
        meta_path = os.path.join(CACHE, "%s-%s-%s.json" % (sha, kind, tag))
        if os.path.exists(meta_path):
            with open(meta_path) as f:
                meta = json.load(f)
            with open(os.path.join(CACHE, meta["file"]), "rb") as f:
                data = f.read()
        else:
            raw = self.repo.blob(sha)
            try:
                data, new_ext, w, h = convert_image(raw, kind)
            except Exception:
                data, new_ext, w, h = raw, None, 0, 0
            if new_ext is None or len(data) >= len(raw) and new_ext != ".jpg":
                data, new_ext = raw, ext.lower()
            meta = {"file": "%s-%s-%s%s" % (sha, kind, tag, new_ext), "ext": new_ext, "w": w, "h": h}
            with open(os.path.join(CACHE, meta["file"]), "wb") as f:
                f.write(data)
            with open(meta_path, "w") as f:
                json.dump(meta, f)
        rel_dir = os.path.join("assets", module)
        os.makedirs(os.path.join(self.docs, rel_dir), exist_ok=True)
        name = stem + meta["ext"]
        rel = os.path.join(rel_dir, name)
        n = 2
        while os.path.exists(os.path.join(self.docs, rel)):
            rel = os.path.join(rel_dir, "%s-%d%s" % (stem, n, meta["ext"]))
            n += 1
        with open(os.path.join(self.docs, rel), "wb") as f:
            f.write(data)
        self.count += 1
        res = rel.replace(os.sep, "/"), meta["w"], meta["h"]
        self.first.setdefault((module, src_path), res)
        return res


# ---------------------------------------------------------------- data

def display_name(name):
    name = re.sub(r"^Tamadoo\s+", "", name.strip())
    return name


def short_name(name):
    return re.split(r"\s+[-–—]\s+|\s*\(", name, maxsplit=1)[0].strip()


def fmt_price(price, currency):
    try:
        p = float(price or 0)
    except (TypeError, ValueError):
        p = 0.0
    if p <= 0:
        return "Free", 0.0
    sym = {"USD": "$", "EUR": "€"}.get(currency or "USD")
    amount = ("%.2f" % p).rstrip("0").rstrip(".") if p != int(p) else "%d" % p
    return (sym + amount) if sym else "%s %s" % (amount, currency), p


def version_label(series_list):
    nums = sorted(int(float(s)) for s in series_list)
    if not nums:
        return ""
    if nums == list(range(nums[0], nums[-1] + 1)) and len(nums) > 2:
        return "%d–%d" % (nums[0], nums[-1])
    return ", ".join(str(n) for n in nums)


# module -> file name of a listing screenshot, where the automatic choice shows too little
SHARE_SHOT = {
    "tamadoo_bank_statement_import_id": "v20_3_transactions.png",
    "tamadoo_document_ai_whatsapp": "v20_2_wa_conversation_form.png",
    "tamadoo_ess_geofence": "v20_m05_checked_in.png",
    "tamadoo_ess_overtime": "v20_m03_overtime_preview.png",
    "tamadoo_ess_payslip": "v18_m02_payslips.png",
    "tamadoo_payroll_id": "v18_2_payslip_ter.png",
    "tamadoo_pos_customer_birthday": "6_birthday_discount.png",
    "tamadoo_pos_member_price": "5_member_discount.png",
    "tamadoo_remove_powered_by": "8_after_login_plain.png",
}
PLAIN_SHOT_RE = re.compile(r"setting|config", re.I)


def pick_shot(repo, tree, module):
    """Blob sha of the listing screenshot for the module picture, or None."""
    desc_dir = "%s/static/description/" % module
    idx_sha = tree.get(desc_dir + "index.html")
    if not idx_sha:
        return None
    paths = []
    for src in re.findall(r'<img[^>]+src="([^"]+)"', repo.blob(idx_sha).decode("utf-8", "replace")):
        if re.match(r"^(https?:|data:|//)", src):
            continue
        path = os.path.normpath(desc_dir + src.split("?")[0].split("#")[0]).replace(os.sep, "/")
        if path in tree and os.path.basename(path) not in ("banner.png", "icon.png") and path not in paths:
            paths.append(path)
    wanted = [p for p in paths if os.path.basename(p) == SHARE_SHOT.get(module)]
    if wanted:
        return tree[wanted[0]]
    if module in SHARE_SHOT:
        print("WARN %s: picture screenshot %s is not in the listing" % (module, SHARE_SHOT[module]), file=sys.stderr)
    plain = [p for p in paths if not PLAIN_SHOT_RE.search(os.path.basename(p))]
    chosen = (plain or paths)[:1]
    return tree[chosen[0]] if chosen else None


def share_text(mod):
    """Title and one-line text for the module picture."""
    summary = mod["summary"]
    tagline = mod["name"][len(mod["short"]):].lstrip(" -–—")
    if mod["name"].startswith(mod["short"]) and tagline and len(summary) > 130:
        summary = tagline
    return mod["short"], summary


def write_pictures(out, rel_dir, key, make, card=True):
    """Write share.jpg (and card.jpg) under out/rel_dir, drawn by make() unless cached under key."""
    os.makedirs(CACHE, exist_ok=True)
    digest = hashlib.sha1(json.dumps(key, sort_keys=True).encode("utf-8")).hexdigest()
    names = {"share.jpg": os.path.join(CACHE, "share-%s.jpg" % digest),
             "card.jpg": os.path.join(CACHE, "card-%s.jpg" % digest)}
    if not all(os.path.exists(p) for p in names.values()):
        im = make()
        for name, im2 in (("share.jpg", im), ("card.jpg", share.card_of(im))):
            with open(names[name], "wb") as f:
                f.write(share.encode(im2))
    os.makedirs(os.path.join(out, rel_dir), exist_ok=True)
    if not card:
        del names["card.jpg"]
    for name, cached in names.items():
        shutil.copy(cached, os.path.join(out, rel_dir, name))
    return rel_dir + "/share.jpg", rel_dir + "/card.jpg"


def load_status(path):
    if not path or not os.path.exists(path):
        return None
    with open(path) as f:
        data = json.load(f)
    return {(r["series"], r["module"]): r.get("http") == 200 for r in data.get("rows", [])}


def collect(repo, status):
    branches = repo.branches()
    trees = {s: repo.tree(s) for s in branches}
    manifests = {}
    for s in branches:
        for path, sha in trees[s].items():
            parts = path.split("/")
            if len(parts) == 2 and parts[1] == "__manifest__.py" and parts[0].startswith("tamadoo_"):
                try:
                    manifests[(s, parts[0])] = ast.literal_eval(repo.blob(sha).decode("utf-8"))
                except Exception as e:
                    print("WARN manifest %s %s: %s" % (s, parts[0], e), file=sys.stderr)
    modules = sorted({m for (_, m) in manifests})
    result = []
    for m in modules:
        series = [s for s in SERIES if (s, m) in manifests and manifests[(s, m)].get("installable", True)]
        if not series:
            continue
        src = next(s for s in SOURCE_ORDER if s in series)
        man = manifests[(src, m)]
        listed = [s for s in series if status is None or status.get((s, m), False)]
        result.append({
            "module": m, "source": src, "series": series, "listed": listed, "manifest": man,
            "tree": trees[src],
        })
    return result, trees


# ---------------------------------------------------------------- html

def esc(s):
    return html.escape(s or "", quote=True)


def meta_desc(text, limit=158):
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    cut = text[:limit - 1].rsplit(" ", 1)[0].rstrip(",;:-")
    return cut + "…"


def page(ctx, rel_path, title, description, body, og_image=None, jsonld=None, extra_head="", base=None):
    """rel_path: page path relative to docs (e.g. 'modules/x/')."""
    root = base if base is not None else "../" * rel_path.count("/")
    canonical = ctx["site_url"] + rel_path
    head = [
        '<!doctype html>',
        '<html lang="en">',
        '<head>',
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<title>%s</title>' % esc(title),
        '<meta name="description" content="%s">' % esc(description),
        '<link rel="canonical" href="%s">' % esc(canonical),
        '<meta property="og:type" content="website">',
        '<meta property="og:site_name" content="Tamadoo Odoo Apps">',
        '<meta property="og:title" content="%s">' % esc(title),
        '<meta property="og:description" content="%s">' % esc(description),
        '<meta property="og:url" content="%s">' % esc(canonical),
    ]
    if og_image:
        head.append('<meta property="og:image" content="%s">' % esc(ctx["site_url"] + og_image))
        if ctx.get("og_size"):
            head.append('<meta property="og:image:width" content="%d">' % ctx["og_size"][0])
            head.append('<meta property="og:image:height" content="%d">' % ctx["og_size"][1])
        head.append('<meta name="twitter:card" content="summary_large_image">')
        head.append('<meta name="twitter:image" content="%s">' % esc(ctx["site_url"] + og_image))
    head += [
        '<meta name="theme-color" content="#714b67">',
        '<link rel="icon" href="%sassets/favicon.svg" type="image/svg+xml">' % root,
        '<link rel="stylesheet" href="%sassets/site.css">' % root,
    ]
    if jsonld:
        head.append('<script type="application/ld+json">%s</script>' %
                    json.dumps(jsonld, ensure_ascii=False).replace("</", "<\\/"))
    head.append(extra_head)
    head.append('</head>')
    nav = "".join('<li><a href="%scategory/%s/">%s</a></li>' % (root, k, esc(n)) for k, n, _ in CATEGORIES)
    for k, n, _, _ in COLLECTIONS:
        nav += '<li><a href="%s%s/">%s</a></li>' % (root, k, esc(n))
        if k == "indonesia" and ctx.get("doc_set"):
            nav += '<li><a href="%s%s">%s</a></li>' % (root, DOC_SET["rel"], esc(DOC_SET["name"]))
    header = (
        '<body>\n<a class="skip" href="#main">Skip to content</a>\n'
        '<header class="site-header"><div class="wrap bar">'
        '<a class="brand" href="%s"><img class="logo" src="%sassets/favicon.svg" width="32" height="32" alt="">Tamadoo <span class="brand-sub">Odoo Apps</span></a>'
        '<nav aria-label="Categories"><details class="menu"><summary>Browse</summary><ul>%s</ul></details></nav>'
        '</div></header>\n<main id="main">\n' % (root, root, nav)
    )
    footer = (
        '\n</main>\n<footer class="site-footer"><div class="wrap">'
        '<p><strong>Tamadoo</strong> &middot; Odoo add-ons made in Indonesia &middot; Odoo 16&ndash;20</p>'
        '<p>Questions or a custom change? <a href="mailto:%s">%s</a> &middot; '
        'Setup videos: <a href="%svideos/">on this site</a>, <a href="%s" rel="noopener">YouTube</a></p>'
        '<p class="fine">All modules are sold and downloaded on the official '
        '<a href="%s" rel="noopener">Odoo Apps Store</a>. Odoo is a trademark of Odoo S.A.; '
        'this site is not affiliated with Odoo S.A.</p>'
        '</div></footer>\n</body>\n</html>\n' % (SUPPORT_EMAIL, SUPPORT_EMAIL, root, YOUTUBE_URL, VENDOR_URL)
    )
    return "\n".join(head) + "\n" + header + body + footer


def count_packs(n):
    return "%d add-on pack%s" % (n, "" if n == 1 else "s")


def card(mod, root, packs=True):
    """packs: the card stands for its add-on packs too (lists where the packs have no card of their own)."""
    price_cls = "free" if mod["price_value"] == 0 else ""
    words = [mod["name"], mod["summary"], mod["module"], mod["cat_name"]]
    packs_line = ""
    if packs and mod["packs"]:
        words += [y["name"] for y in mod["packs"]]
        packs_line = '<span class="card-packs">+ %s</span>' % count_packs(len(mod["packs"]))
    return (
        '<li class="card" data-cat="%s" data-free="%s" data-q="%s">'
        '<a href="%smodules/%s/">'
        '<img src="%s%s" alt="" width="%d" height="%d" loading="lazy" decoding="async">'
        '<span class="card-body"><span class="card-title">%s</span>'
        '<span class="card-sum">%s</span>%s'
        '<span class="card-meta"><span class="price %s">%s</span><span class="vers">Odoo %s</span></span>'
        '</span></a></li>'
    ) % (mod["cat"], "1" if mod["price_value"] == 0 else "0", esc(" ".join(words).lower()), root, mod["module"],
         root, esc(mod["card"]), mod["card_size"][0], mod["card_size"][1],
         esc(mod["name"]), esc(mod["summary"]), packs_line, price_cls,
         esc(mod["price"]), esc(mod["versions"]))


def store_buttons(mod):
    out = []
    for s in mod["series"]:
        if s in mod["listed"]:
            out.append('<a class="btn btn-store" href="%s" rel="noopener">'
                       '<span>Get it on the Odoo Apps Store</span><small>Odoo %s</small></a>'
                       % (esc(STORE_URL.format(series=s, module=mod["module"])), s))
    pending = [s for s in mod["series"] if s not in mod["listed"]]
    note = ""
    if pending:
        note = ('<p class="note">Odoo %s: not listed on the store yet. Ask at '
                '<a href="mailto:%s">%s</a>.</p>' % (", ".join(pending), SUPPORT_EMAIL, SUPPORT_EMAIL))
    return '<div class="store-buttons">%s</div>%s' % ("".join(out), note)


def jsonld_app(ctx, mod):
    data = {
        "@context": "https://schema.org",
        "@type": "SoftwareApplication",
        "name": mod["name"],
        "description": mod["summary"],
        "applicationCategory": "BusinessApplication",
        "applicationSubCategory": mod["cat_name"],
        "operatingSystem": "Odoo " + ", ".join(sorted(mod["series"])),
        "softwareVersion": mod["version"],
        "url": ctx["site_url"] + "modules/%s/" % mod["module"],
        "image": ctx["site_url"] + mod["share"],
        "author": {"@type": "Organization", "name": "Tamadoo", "email": SUPPORT_EMAIL},
        "offers": {
            "@type": "Offer",
            "price": ("%.2f" % mod["price_value"]),
            "priceCurrency": mod["currency"],
            "availability": "https://schema.org/InStock" if mod["listed"] else "https://schema.org/PreOrder",
            "url": STORE_URL.format(series=(mod["listed"] or mod["series"])[0], module=mod["module"]),
        },
    }
    video = ctx["videos"].get(mod["module"])
    if isinstance(video, dict):
        data["video"] = {
            "@type": "VideoObject",
            "name": "%s demo" % mod["name"],
            "description": mod["summary"],
            "thumbnailUrl": ctx["site_url"] + "videos/" + video["poster"],
            "contentUrl": ctx["site_url"] + "videos/" + video["file"],
            "uploadDate": video["date"],
            "duration": "PT%dS" % round(video["seconds"]),
        }
        if video.get("youtube"):
            data["video"]["url"] = video["youtube"]
    return data


def build_module_page(ctx, mod, images, repo):
    m = mod["module"]
    tree = mod["tree"]
    desc_dir = "%s/static/description/" % m

    def resolve(src):
        if not src or re.match(r"^(https?:|data:|//)", src):
            return None
        path = os.path.normpath(desc_dir + src.split("?")[0].split("#")[0]).replace(os.sep, "/")
        sha = tree.get(path)
        if not sha:
            return None
        rel, w, h = images.put(m, path, sha, "shot")
        return "../../" + rel, w, h

    cleaner = DescriptionCleaner(resolve, version_neutral(repo, mod, ctx["trees"]))
    idx_sha = tree.get(desc_dir + "index.html")
    raw_desc = repo.blob(idx_sha).decode("utf-8", "replace") if idx_sha else ""
    raw_desc = re.sub(r'<div[^>]*>\s*<a href="https://tamadoo-odoo\.github\.io/modules/[^"]*"[^>]*>.*?</a>\s*<div[^>]*>[^<]*</div>\s*</div>',
                      "", raw_desc, flags=re.S)
    raw_desc = raw_desc.replace("tamadoo.com &#183; ", "")
    body_html = cleaner.clean(raw_desc) if idx_sha else ""
    mod["dropped_images"] = cleaner.dropped_images
    shots = body_html.count("<img ")
    mod["shots"] = shots

    video = ctx["videos"].get(m) or mod["manifest"].get("youtube_id") or ""
    video_html = ""
    if isinstance(video, dict):
        video_html = (
            '<section class="video"><h2>Video</h2><div class="video-frame">'
            '<video controls preload="none" playsinline width="1280" height="720" poster="../../videos/%s" '
            'aria-label="%s demo video"><source src="../../videos/%s" type="video/mp4"></video></div>'
            '<p class="note">Screen recording in Odoo 20.0 with demo data, no sound.%s</p></section>'
            % (esc(video["poster"]), esc(mod["name"]), esc(video["file"]),
               (' Also on <a href="%s" rel="noopener">YouTube</a>.' % esc(video["youtube"])) if video.get("youtube") else ""))
    elif re.match(r"^[A-Za-z0-9_-]{6,20}$", video or ""):
        video_html = (
            '<section class="video"><h2>Video</h2><div class="video-frame">'
            '<iframe src="https://www.youtube-nocookie.com/embed/%s" title="%s video" loading="lazy" '
            'allow="encrypted-media; picture-in-picture" allowfullscreen></iframe></div></section>'
            % (video, esc(mod["name"])))

    related = [x for x in ctx["modules"] if x["cat"] == mod["cat"] and x["module"] != m and not x["base"]][:4]
    related_html = ""
    base = mod["base"]
    base_note = packs_html = ""
    if base:
        base_note = ('<p class="pack-of">Add-on pack for <a href="../%s/">%s</a>. '
                     'That module must be installed first.</p>' % (base["module"], esc(base["short"])))
        family = [base] + [x for x in base["packs"] if x is not mod]
        related_html = ('<section class="related"><h2>%s and its other packs</h2><ul class="cards">%s</ul>'
                        '<p><a href="../../designs/">All design modules and packs &rarr;</a></p></section>'
                        % (esc(base["short"]), "".join(card(x, "../../", packs=False) for x in family)))
    elif mod["packs"]:
        packs_html = ('<section class="packs"><h2>Add-on packs for %s</h2>'
                      '<p>Each pack is a separate module on the Odoo Apps Store and needs %s installed.</p>'
                      '<ul class="cards">%s</ul>'
                      '<p><a href="../../designs/">All design modules and packs &rarr;</a></p></section>'
                      % (esc(mod["short"]), esc(mod["short"]), "".join(card(x, "../../") for x in mod["packs"])))
    set_html = ""
    if m in SET_MODULES and ctx.get("doc_set"):
        others = [x for x in ctx["doc_set"] if x["module"] != m]
        set_html = ('<section class="related"><h2>Used together: %s</h2>'
                    '<p>%s works next to these modules for the paperwork of a company in Indonesia. '
                    '<a href="../../%s">How they fit together &rarr;</a></p><ul class="cards">%s</ul></section>'
                    % (esc(DOC_SET["name"]), esc(mod["short"]), DOC_SET["rel"],
                       "".join(card(x, "../../") for x in others)))
    if related and not base:
        related_html = ('<section class="related"><h2>More %s apps</h2><ul class="cards">%s</ul>'
                        '<p><a href="../../category/%s/">All %s apps &rarr;</a></p></section>'
                        % (esc(mod["cat_name"]), "".join(card(x, "../../") for x in related),
                           mod["cat"], esc(mod["cat_name"])))

    title = "%s for Odoo %s | Tamadoo" % (mod["short"], mod["versions"])
    description = meta_desc("%s. %s app for Odoo %s, %s on the Odoo Apps Store." % (
        mod["summary"].rstrip("."), mod["cat_name"], mod["versions"],
        "free" if mod["price_value"] == 0 else mod["price"]))
    crumbs = ('<nav class="crumbs" aria-label="Breadcrumb"><a href="../../">Home</a> &rsaquo; '
              '<a href="../../category/%s/">%s</a> &rsaquo; %s</nav>'
              % (mod["cat"], esc(mod["cat_name"]),
                 ('<a href="../%s/">%s</a> &rsaquo; ' % (base["module"], esc(base["short"])) if base else "")
                 + "<span>%s</span>" % esc(mod["short"])))
    vers_chips = "".join('<li>%s</li>' % s for s in sorted(mod["series"], key=float))
    body = (
        '<div class="wrap">%s'
        '<article class="module">'
        '<header class="module-head">'
        '<div class="module-intro">'
        '<h1>%s</h1>'
        '<p class="lead">%s</p>%s'
        '<dl class="facts"><div><dt>Price</dt><dd class="price-big">%s</dd></div>'
        '<div><dt>Odoo versions</dt><dd><ul class="chips">%s</ul></dd></div>'
        '<div class="wide"><dt>Technical name</dt><dd><code>%s</code></dd></div>'
        '<div><dt>License</dt><dd>%s</dd></div></dl>'
        '%s'
        '</div>'
        '<img class="banner" src="../../%s" alt="%s banner" width="%d" height="%d">'
        '</header>'
        '%s'
        '<section class="desc" aria-label="Module description">'
        '<p class="note">Text and screenshots below are from the Odoo %s version of this module.</p>'
        '%s'
        '</section>%s'
        '<section class="cta"><h2>Get %s</h2>%s'
        '<p>Questions before buying? Write to <a href="mailto:%s">%s</a>.</p></section>'
        '</article>%s%s</div>'
    ) % (crumbs, esc(mod["name"]), esc(mod["summary"]), base_note, esc(mod["price"]), vers_chips, esc(m),
         esc(mod["license"]), store_buttons(mod), esc(mod["share"]), esc(mod["short"]),
         mod["share_size"][0], mod["share_size"][1], video_html,
         mod["source"], body_html, packs_html, esc(mod["short"]), store_buttons(mod), SUPPORT_EMAIL, SUPPORT_EMAIL,
         set_html, related_html)
    rel = "modules/%s/" % m
    return rel, page(ctx, rel, title, description, body, og_image=mod["share"], jsonld=jsonld_app(ctx, mod))


SEARCH_JS = """<script>
(function(){
var q=document.getElementById('q'),c=document.getElementById('cat'),f=document.getElementById('free'),
list=document.getElementById('all'),out=document.getElementById('count');
if(!q||!list)return;
document.getElementById('filters').hidden=false;
var cards=list.querySelectorAll('.card');
function run(){
var words=q.value.toLowerCase().split(/\\s+/).filter(Boolean),cat=c.value,fr=f.value,n=0;
cards.forEach(function(el){
var ok=(!cat||el.dataset.cat===cat)&&(!fr||el.dataset.free===fr)&&words.every(function(w){return el.dataset.q.indexOf(w)>=0;});
el.hidden=!ok;if(ok)n++;});
out.textContent=n+(n===1?' app':' apps');}
[q,c,f].forEach(function(el){el.addEventListener('input',run);el.addEventListener('change',run);});
var p=new URLSearchParams(location.search).get('q');if(p){q.value=p;}
run();
})();
</script>"""


def build_home(ctx):
    packs = sum(1 for x in ctx["modules"] if x["base"])
    mods = [x for x in ctx["modules"] if not x["base"]]
    by_cat = {k: [x for x in mods if x["cat"] == k] for k, _, _ in CATEGORIES}
    free = sum(1 for x in mods if x["price_value"] == 0)
    cats_html = "".join(
        '<li><a href="category/%s/"><span class="cat-name">%s</span>'
        '<span class="cat-count">%d apps</span><span class="cat-desc">%s</span></a></li>'
        % (k, esc(n), len(by_cat[k]), esc(d)) for k, n, d in CATEGORIES if by_cat[k])
    featured = [x for f in FEATURED for x in mods if x["module"] == f]
    cols_html = ""
    for k, _, h, d in COLLECTIONS:
        found = collection_mods(ctx, k)
        if not found:
            continue
        in_packs = sum(1 for x in found if x["base"])
        count = "%d %s" % (len(found) - in_packs, "videos" if k == "videos" else "apps")
        if in_packs:
            count += " and %s" % count_packs(in_packs)
        cols_html += ('<li><a href="%s/"><span class="cat-name">%s</span>'
                      '<span class="cat-count">%s</span><span class="cat-desc">%s</span></a></li>'
                      % (k, esc(h), count, esc(d)))
    if ctx.get("doc_set"):
        set_packs = sum(len(x["packs"]) for x in ctx["doc_set"])
        cols_html += ('<li><a href="%s"><span class="cat-name">%s</span>'
                      '<span class="cat-count">%d apps%s</span><span class="cat-desc">%s</span></a></li>'
                      % (DOC_SET["rel"], esc(DOC_SET["name"]), len(ctx["doc_set"]),
                         " and %s" % count_packs(set_packs) if set_packs else "", esc(DOC_SET["desc"])))
    opts = "".join('<option value="%s">%s</option>' % (k, esc(n)) for k, n, _ in CATEGORIES if by_cat[k])
    body = (
        '<section class="hero"><div class="wrap">'
        '<h1>Odoo apps for POS, Sales, Inventory, Accounting, HR and Website</h1>'
        '<p class="lead">Tamadoo makes add-on modules for Odoo in Indonesia: %d apps%s for '
        'Odoo 16, 17, 18, 19 and 20, %d of the apps free. Every app is sold and downloaded on the '
        'official Odoo Apps Store.</p>'
        '<form class="hero-search" action="./" method="get" role="search">'
        '<label for="hq" class="sr">Search apps</label>'
        '<input id="hq" name="q" type="search" placeholder="Search apps, e.g. QRIS, payroll, commission">'
        '<button type="submit" class="btn">Search</button></form>'
        '<ul class="hero-points"><li>Odoo 16.0 &ndash; 20.0</li><li>%d free apps</li>'
        '<li>Indonesian localisation: PPh 21, BPJS, QRIS, Terbilang</li></ul>'
        '</div></section>'
        '<div class="wrap">'
        '<section aria-labelledby="cats"><h2 id="cats">Browse by category</h2><ul class="cats">%s</ul></section>'
        '<section aria-labelledby="cols"><h2 id="cols">Start here</h2><ul class="cats">%s</ul></section>'
        '<section aria-labelledby="feat"><h2 id="feat">Featured apps</h2><ul class="cards">%s</ul></section>'
        '<section aria-labelledby="allh"><h2 id="allh">All apps</h2>'
        '<div id="filters" class="filters" hidden>'
        '<label>Search <input id="q" type="search" placeholder="Name or keyword"></label>'
        '<label>Category <select id="cat"><option value="">All categories</option>%s</select></label>'
        '<label>Price <select id="free"><option value="">Free and paid</option>'
        '<option value="1">Free only</option><option value="0">Paid only</option></select></label>'
        '<output id="count" aria-live="polite"></output></div>'
        '<ul id="all" class="cards">%s</ul></section>'
        '<section class="contact" aria-labelledby="contact"><h2 id="contact">Contact</h2>'
        '<p>Questions about an app, a version you need, or a custom change: '
        '<a href="mailto:%s">%s</a>.</p>'
        '<p>Buying and downloading happens on <a href="%s" rel="noopener">apps.odoo.com</a>; '
        'each app page here links to its store listing for every Odoo version.</p></section>'
        '</div>'
    ) % (len(mods), " and %s" % count_packs(packs) if packs else "", free, free, cats_html, cols_html, "".join(card(x, "") for x in featured), opts,
         "".join(card(x, "") for x in mods), SUPPORT_EMAIL, SUPPORT_EMAIL, VENDOR_URL)
    body += SEARCH_JS
    title = "Tamadoo Odoo Apps: POS, Sales, Inventory, Accounting, HR | Odoo 16-20"
    description = meta_desc("%d Odoo add-ons by Tamadoo for Point of Sale, Sales, Inventory, Accounting, "
                            "HR & Payroll and Website. Odoo 16 to 20, made in Indonesia, %d free apps."
                            % (len(ctx["modules"]), free))
    jsonld = {"@context": "https://schema.org", "@type": "Organization", "name": "Tamadoo",
              "url": ctx["site_url"], "email": SUPPORT_EMAIL,
              "description": "Odoo add-on modules made in Indonesia."}
    return "", page(ctx, "", title, description, body, og_image=ctx["og_default"], jsonld=jsonld)


def build_category(ctx, key):
    _, name, desc = CAT_BY_KEY[key]
    mods = [x for x in ctx["modules"] if x["cat"] == key and not x["base"]]
    if not mods:
        return None
    free = sum(1 for x in mods if x["price_value"] == 0)
    packs = sum(len(x["packs"]) for x in mods)
    packs_note = ""
    if packs:
        packs_note = (' Add-on packs are listed on the page of their module and under '
                      '<a href="../../designs/">Designs</a>.')
    body = (
        '<div class="wrap"><nav class="crumbs" aria-label="Breadcrumb"><a href="../../">Home</a> &rsaquo; '
        '<span>%s</span></nav>'
        '<header class="cat-head"><h1>%s apps for Odoo</h1><p class="lead">%s %d apps%s, %d free, for Odoo 16 to 20.%s</p></header>'
        '<ul class="cards">%s</ul></div>'
    ) % (esc(name), esc(name), esc(desc), len(mods), " and %s" % count_packs(packs) if packs else "", free,
         packs_note, "".join(card(x, "../../") for x in mods))
    title = "%s Apps for Odoo 16-20 | Tamadoo" % name
    names = ", ".join(x["short"] for x in mods[:6])
    description = meta_desc("%s %s and more." % (desc, names))
    rel = "category/%s/" % key
    jsonld = {"@context": "https://schema.org", "@type": "ItemList", "name": "%s apps for Odoo" % name,
              "itemListElement": [{"@type": "ListItem", "position": i + 1,
                                   "url": ctx["site_url"] + "modules/%s/" % x["module"], "name": x["name"]}
                                  for i, x in enumerate(mods)]}
    return rel, page(ctx, rel, title, description, body, og_image=ctx["og_default"], jsonld=jsonld)


def collection_mods(ctx, key):
    mods = ctx["modules"]
    if key == "free":
        return [x for x in mods if x["price_value"] == 0]
    if key == "videos":
        return [x for x in mods if isinstance(ctx["videos"].get(x["module"]), dict)]
    if key == "designs":
        bases = [x for x in mods if x["packs"]]
        bases.sort(key=lambda x: DESIGN_ORDER.index(x["module"]) if x["module"] in DESIGN_ORDER else len(DESIGN_ORDER))
        return [y for x in bases for y in [x] + x["packs"]]
    return [x for f in INDONESIA for x in mods if x["module"] == f]


def pack_links(mod, root):
    """Text links to the packs of a module: "Pack 1: Split, Spine, Baseline"."""
    out = []
    for y in mod["packs"]:
        label = "Pack %s" % PACK_RE.search(y["module"]).group(1)
        tagline = y["name"][len(y["short"]):].lstrip(" -–—") if y["name"].startswith(y["short"]) else ""
        out.append('<li><a href="%smodules/%s/">%s</a></li>'
                   % (root, y["module"], esc("%s: %s" % (label, tagline) if tagline else y["name"])))
    return '<ul class="pack-links">%s</ul>' % "".join(out)


def video_card(ctx, mod, root):
    video = ctx["videos"][mod["module"]]
    secs = int(round(video["seconds"]))
    return (
        '<li class="card vid"><a href="%smodules/%s/">'
        '<img src="%svideos/%s" alt="" width="1280" height="720" loading="lazy" decoding="async">'
        '<span class="card-body"><span class="card-title">%s</span>'
        '<span class="card-sum">%s</span>'
        '<span class="card-meta"><span class="vers">Video %d:%02d</span><span class="vers">Odoo %s</span></span>'
        '</span></a></li>'
    ) % (root, mod["module"], root, esc(video["poster"]), esc(mod["name"]), esc(mod["summary"]),
         secs // 60, secs % 60, esc(mod["versions"]))


def build_collection(ctx, key):
    _, name, h1, desc = next(c for c in COLLECTIONS if c[0] == key)
    mods = collection_mods(ctx, key)
    if not mods:
        return None
    if key == "videos":
        listing = '<ul class="cards">%s</ul>' % "".join(video_card(ctx, x, "../") for x in mods)
        count = "%d videos." % len(mods)
    elif key == "designs":
        bases = [x for x in mods if x["packs"]]
        jump = "".join('<li><a href="#f-%s">%s</a></li>' % (x["module"], esc(x["short"])) for x in bases)
        set_line = ""
        if ctx.get("doc_set"):
            set_line = ('<p>For a company in Indonesia, <a href="../%s">%s</a> shows how the invoice designs, '
                        'kwitansi and HR letters work with terbilang and Roman-month numbers.</p>'
                        % (DOC_SET["rel"], esc(DOC_SET["name"])))
        listing = (
            '<nav class="jump" aria-label="Design modules"><ul>%s</ul></nav>'
            '<section class="how" aria-labelledby="how"><h2 id="how">How add-on packs work</h2><ul>'
            '<li>A module in this list works on its own and brings its first set of designs.</li>'
            '<li>An add-on pack is a separate module on the Odoo Apps Store. It needs its module installed '
            'and puts three more designs, or letters, in the same list you already choose from.</li>'
            '<li>Packs do not depend on each other: install one, several or none.</li>'
            '</ul>%s</section>' % (jump, set_line)
        ) + "".join(
            '<section class="family" aria-labelledby="f-%s"><h2 id="f-%s"><a href="../modules/%s/">%s</a></h2>'
            '<p>%s</p><ul class="cards">%s</ul></section>'
            % (x["module"], x["module"], x["module"], esc(x["short"]), esc(x["summary"]),
               "".join(card(y, "../", packs=False) for y in [x] + x["packs"])) for x in bases)
        count = "%d modules and %d add-on packs." % (len(bases), len(mods) - len(bases))
    else:
        listing = '<ul class="cards">%s</ul>' % "".join(card(x, "../") for x in mods)
        count = "%d apps." % len(mods)
        if key == "indonesia" and ctx.get("doc_set"):
            listing = ('<p class="pack-of"><a href="documents/">%s</a>: how the invoice designs, terbilang, '
                       'Roman-month numbers, kwitansi and HR letters work together as one set.</p>'
                       % esc(DOC_SET["name"])) + listing
    body = (
        '<div class="wrap"><nav class="crumbs" aria-label="Breadcrumb"><a href="../">Home</a> &rsaquo; '
        '<span>%s</span></nav>'
        '<header class="cat-head"><h1>%s</h1><p class="lead">%s %s</p></header>'
        '%s</div>'
    ) % (esc(name), esc(h1), esc(desc), count, listing)
    title = "%s, Odoo 16-20 | Tamadoo" % h1
    rel = "%s/" % key
    jsonld = {"@context": "https://schema.org", "@type": "ItemList", "name": h1,
              "itemListElement": [{"@type": "ListItem", "position": i + 1,
                                   "url": ctx["site_url"] + "modules/%s/" % x["module"], "name": x["name"]}
                                  for i, x in enumerate(mods)]}
    return rel, page(ctx, rel, title, meta_desc(desc), body, og_image=ctx["og_default"], jsonld=jsonld)


def set_modules(mods):
    """Modules of DOC_SET to show: every module of a part whose first module has a store listing."""
    by_name = {x["module"]: x for x in mods}
    shown = []
    for part in DOC_SET["parts"]:
        lead = by_name.get(part["modules"][0])
        if lead and lead["listed"]:
            shown += [by_name[m] for m in part["modules"] if m in by_name and by_name[m]["listed"]]
    return shown


def build_doc_set(ctx, repo):
    shown = {x["module"]: x for x in ctx["doc_set"]}
    if not shown:
        return None
    rel = DOC_SET["rel"]
    root = "../" * rel.count("/")
    images = ctx["images"]
    flow = "".join("<li>%s</li>" % text for needs, text in DOC_SET["flow"] if all(m in shown for m in needs))
    parts, jump = [], []
    for part in DOC_SET["parts"]:
        mods = [shown[m] for m in part["modules"] if m in shown]
        if not mods or mods[0]["module"] != part["modules"][0]:
            continue
        figure = ""
        owner, end = part["shot"]
        desc_dir = "%s/static/description/" % owner
        tree = shown[owner]["tree"] if owner in shown else {}
        paths = [p for p in sorted(tree) if p.startswith(desc_dir)
                 and re.fullmatch(r"(v\d+_)?%s\.(png|jpg|jpeg|webp)" % re.escape(end), os.path.basename(p))]
        if paths:
            src, w, h = images.first.get((owner, paths[0])) or images.put(owner, paths[0], tree[paths[0]], "shot")
            figure = ('<figure><a href="%smodules/%s/"><img src="%s%s" alt="%s"%s loading="lazy" decoding="async"></a>'
                      '<figcaption>From the store listing of %s.</figcaption></figure>'
                      % (root, owner, root, esc(src), esc(part["alt"]),
                         ' width="%d" height="%d"' % (w, h) if w else "", esc(shown[owner]["short"])))
        else:
            print("WARN set page: no screenshot *%s for %s" % (end, owner), file=sys.stderr)
        packs = ""
        if mods[0]["packs"] and part.get("packs_text"):
            packs = "<p>%s</p>%s" % (part["packs_text"], pack_links(mods[0], root))
        jump.append('<li><a href="#%s">%s</a></li>' % (part["id"], esc(part["title"])))
        parts.append(
            '<section class="set-part" aria-labelledby="%s"><h2 id="%s">%s</h2>%s%s%s'
            '<ul class="cards">%s</ul></section>'
            % (part["id"], part["id"], esc(part["title"]), "".join("<p>%s</p>" % t for t in part["text"]),
               figure, packs, "".join(card(x, root) for x in mods)))
    body = (
        '<div class="wrap"><nav class="crumbs" aria-label="Breadcrumb"><a href="%s">Home</a> &rsaquo; '
        '<a href="../">Indonesia</a> &rsaquo; <span>%s</span></nav>'
        '<header class="cat-head"><h1>%s</h1><p class="lead">%s</p></header>'
        '<nav class="jump" aria-label="Parts of the set"><ul>%s</ul></nav>'
        '<section class="how" aria-labelledby="flow"><h2 id="flow">%s</h2><ol>%s</ol><p>%s</p></section>'
        '%s'
        '<section class="set-more" aria-labelledby="more"><h2 id="more">More for Indonesia, more designs</h2>'
        '<p>Payroll with PPh 21 and BPJS, statutory leave, bank statement import and QRIS at the Point of Sale '
        'are on the <a href="../">Indonesia</a> page. Designs for e-mails, the login page, product labels, '
        'certificates and employee ID cards are under <a href="%sdesigns/">Designs</a>.</p>'
        '<p>A document your company needs that is not here? Write to <a href="mailto:%s">%s</a>.</p></section>'
        '</div>'
    ) % (root, esc(DOC_SET["name"]), esc(DOC_SET["h1"]), esc(DOC_SET["lead"]), "".join(jump),
         esc(DOC_SET["flow_title"]), flow, esc(DOC_SET["flow_note"]), "".join(parts), root,
         SUPPORT_EMAIL, SUPPORT_EMAIL)
    title = "%s: invoice designs, terbilang, kwitansi, HR letters | Tamadoo" % DOC_SET["h1"]
    listed = list(shown.values())
    jsonld = {"@context": "https://schema.org", "@type": "ItemList", "name": DOC_SET["h1"],
              "itemListElement": [{"@type": "ListItem", "position": i + 1,
                                   "url": ctx["site_url"] + "modules/%s/" % x["module"], "name": x["name"]}
                                  for i, x in enumerate(listed)]}
    return rel, page(ctx, rel, title, meta_desc(DOC_SET["desc"]), body, og_image=ctx["og_default"], jsonld=jsonld)


def build_404(ctx):
    body = ('<div class="wrap narrow"><h1>Page not found</h1>'
            '<p>This page does not exist. Try the <a href="./">list of all Odoo apps</a> or one of the categories above.</p></div>')
    html_text = page(ctx, "404.html", "Page not found | Tamadoo Odoo Apps", "Page not found.", body,
                     extra_head='<meta name="robots" content="noindex">', base=ctx["site_url"])
    return html_text.replace('<link rel="canonical" href="%s404.html">\n' % ctx["site_url"], "")


FAVICON = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "brand", "logo.svg")).read() + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--site-url", default=os.environ.get("SITE_URL", SITE_URL),
                    help="public base URL, e.g. https://tamadoo-odoo.github.io/ or https://user.github.io/tamadoo/")
    ap.add_argument("--store", default=DEFAULT_STORE, help="path to the tamadoo_store git repository")
    ap.add_argument("--status", default=DEFAULT_STATUS,
                    help="store_status.json from the store audit; series not listed there get no store button")
    ap.add_argument("--no-status", action="store_true", help="link every series, ignore the audit file")
    ap.add_argument("--out", default=os.path.join(ROOT, "docs"))
    args = ap.parse_args()
    site_url = args.site_url.rstrip("/") + "/"
    repo = Repo(args.store)
    status = None if args.no_status else load_status(args.status)
    print("store status: %s" % ("not used" if status is None else args.status))
    print("Pillow: %s" % ("yes" if Image else "no, images copied unchanged"))
    own_pictures = share.available()
    print("module pictures: %s" % ("drawn by the site" if own_pictures else "STORE BANNERS (Pillow or brand/fonts missing)"))

    out = args.out
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(os.path.join(out, "assets"))
    shutil.copy(os.path.join(HERE, "site.css"), os.path.join(out, "assets", "site.css"))
    with open(os.path.join(out, "assets", "favicon.svg"), "w") as f:
        f.write(FAVICON)
    open(os.path.join(out, ".nojekyll"), "w").close()
    root_files = os.path.join(HERE, "root_files")
    for name in sorted(os.listdir(root_files)) if os.path.isdir(root_files) else []:
        shutil.copy(os.path.join(root_files, name), os.path.join(out, name))

    videos_path = os.path.join(HERE, "videos.json")
    videos = json.load(open(videos_path)) if os.path.exists(videos_path) else {}
    video_dir = os.path.join(HERE, "videos")
    for key, video in list(videos.items()):
        if isinstance(video, dict):
            missing = [f for f in (video["file"], video["poster"]) if not os.path.isfile(os.path.join(video_dir, f))]
            if missing:
                print("video files missing for %s: %s" % (key, ", ".join(missing)))
                del videos[key]
    if any(isinstance(v, dict) for v in videos.values()):
        shutil.copytree(video_dir, os.path.join(out, "videos"))
    images = ImageStore(repo, out)
    raw, trees = collect(repo, status)
    mods = []
    for r in raw:
        man = r["manifest"]
        m = r["module"]
        name = display_name(man.get("name") or m)
        price, pval = fmt_price(man.get("price"), man.get("currency"))
        banner = None
        if not own_pictures:
            banner_path = "%s/static/description/banner.png" % m
            for s in [r["source"]] + [x for x in SOURCE_ORDER if x in r["series"] and x != r["source"]]:
                t = r["tree"] if s == r["source"] else repo.tree(s)
                if banner_path in t:
                    banner = images.put(m, banner_path, t[banner_path], "banner")[0]
                    break
        cat = category_key(man.get("category"))
        mods.append({
            "module": m, "name": name, "short": short_name(name),
            "summary": " ".join((man.get("summary") or name).split()),
            "price": price, "price_value": pval, "currency": man.get("currency") or "USD",
            "license": man.get("license") or "", "version": man.get("version") or "",
            "series": r["series"], "listed": r["listed"], "source": r["source"],
            "versions": version_label(r["series"]), "cat": cat, "cat_name": CAT_BY_KEY[cat][1],
            "share": banner, "card": banner, "share_size": (560, 280), "card_size": (560, 280),
            "manifest": man, "tree": r["tree"],
            "date": repo.last_date(r["source"], m),
        })
    shorts = [x["short"] for x in mods]
    for x in mods:
        if shorts.count(x["short"]) > 1:
            x["short"] = x["name"]
    mods.sort(key=lambda x: ([c[0] for c in CATEGORIES].index(x["cat"]), x["name"].lower()))
    og_default, og_size = None, None
    if own_pictures:
        src_hash = share.source_hash()
        og_size = (share.W, share.H)
        for x in mods:
            title, text = share_text(x)
            free = x["price_value"] == 0
            shot_sha = pick_shot(repo, x["tree"], x["module"])
            poster = None
            if not shot_sha and isinstance(videos.get(x["module"]), dict):
                with open(os.path.join(video_dir, videos[x["module"]]["poster"]), "rb") as f:
                    poster = f.read()
            key = [src_hash, title, text, x["versions"], free, x["cat_name"],
                   shot_sha or (hashlib.sha1(poster).hexdigest() if poster else "")]
            x["share"], x["card"] = write_pictures(
                out, "assets/" + x["module"], key,
                lambda: share.module_picture(title, text, x["versions"], free, x["cat_name"],
                                             repo.blob(shot_sha) if shot_sha else poster))
            x["share_size"], x["card_size"] = og_size, (share.CARD_W, share.CARD_H)
        cat_names = [n for k, n, _ in CATEGORIES if any(x["cat"] == k for x in mods)]
        og_default = write_pictures(out, "assets/tamadoo", [src_hash, cat_names],
                                    lambda: share.neutral_picture(cat_names), card=False)[0]
    else:
        for x in mods:
            x["share"] = x["card"] = x["share"] or mods[0]["share"]
    link_packs(mods)
    ctx = {"site_url": site_url, "modules": mods, "videos": videos, "og_default": og_default, "og_size": og_size,
           "trees": trees, "images": images, "doc_set": set_modules(mods)}

    pages = {}
    for mod in mods:
        rel, text = build_module_page(ctx, mod, images, repo)
        pages[rel] = text
    for k, _, _ in CATEGORIES:
        res = build_category(ctx, k)
        if res:
            pages[res[0]] = res[1]
    for k, _, _, _ in COLLECTIONS:
        res = build_collection(ctx, k)
        if res:
            pages[res[0]] = res[1]
    res = build_doc_set(ctx, repo)
    if res:
        pages[res[0]] = res[1]
    rel, text = build_home(ctx)
    pages[rel] = text
    for rel, text in pages.items():
        path = os.path.join(out, rel, "index.html") if rel.endswith("/") or rel == "" else os.path.join(out, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    with open(os.path.join(out, "404.html"), "w", encoding="utf-8") as f:
        f.write(build_404(ctx))

    today = max(x["date"] for x in mods)
    dates = {"modules/%s/" % x["module"]: x["date"] for x in mods}
    urls = []
    for rel in sorted(pages, key=lambda r: (r.count("/"), r)):
        urls.append("<url><loc>%s</loc><lastmod>%s</lastmod></url>" % (
            esc(site_url + rel), dates.get(rel, today)))
    with open(os.path.join(out, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n%s\n</urlset>\n' % "\n".join(urls))
    with open(os.path.join(out, "robots.txt"), "w") as f:
        f.write("User-agent: *\nAllow: /\n\nSitemap: %ssitemap.xml\n" % site_url)

    print("listing texts made version-neutral: %d in %d modules"
          % (sum(x.get("neutral", 0) for x in mods), sum(1 for x in mods if x.get("neutral"))))
    dropped = sum(len(x.get("dropped_images", [])) for x in mods)
    no_btn = sum(len(x["series"]) - len(x["listed"]) for x in mods)
    size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(out) for f in fs)
    print("modules: %d  pages: %d (+404)  images written: %d  store buttons: %d  series not listed: %d"
          % (len(mods), len(pages), images.count, sum(len(x["listed"]) for x in mods), no_btn))
    print("description images missing in repo (dropped): %d" % dropped)
    for x in mods:
        for d in x.get("dropped_images", []):
            print("  missing: %s %s" % (x["module"], d))
    print("site size: %.1f MB in %s" % (size / 1e6, out))


if __name__ == "__main__":
    main()
