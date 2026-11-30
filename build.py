#!/usr/bin/env python3
"""Build a static, offline RISC-V reference site.

Sources (all openly licensed):
  udb/      RISC-V Unified Database (riscv/riscv-unified-db; data BSD-3-Clause-Clear): instructions, CSRs, extensions
  opcodes/  riscv-opcodes (riscv/riscv-opcodes; BSD-3): extra (mostly unratified) instruction encodings not in the UDB
  spec PDF  riscv-isa-manual release (CC-BY-4.0) in $RISCVREF_PDF_DIR (default ./pdfs), linked by section page

    python3 build.py [--out site]
Needs PyYAML (python3-yaml). Writes site.tmp/ then swaps it in.
"""
import argparse, csv, glob, html, json, os, re, shutil, subprocess, time, urllib.parse
from collections import defaultdict
import yaml

ROOT = os.path.dirname(os.path.abspath(__file__))
UDB = os.path.join(ROOT, "udb", "spec", "std", "isa")
OPC = os.path.join(ROOT, "opcodes")
SPEC_DIR = os.path.abspath(os.environ.get("RISCVREF_PDF_DIR") or os.path.join(ROOT, "pdfs"))
esc = lambda s: html.escape("" if s is None else str(s), quote=True)
STATE_CLASS = {"ratified": "ok", "frozen": "fz", "development": "dev", "unratified": "un"}


def safe(name):
    return re.sub(r"[^A-Za-z0-9_.+-]+", "_", name or "") or "x"


def git_rev(path):
    try:
        return subprocess.run(["git", "-C", path, "log", "-1", "--format=%h %cs"], capture_output=True, text=True).stdout.strip()
    except Exception:
        return ""

# ---------------------------------------------------------------- AsciiDoc-ish text -> HTML

def adoc(text, link=None):
    """Small AsciiDoc subset used in UDB descriptions: paragraphs, lists, NOTE blocks, tables, `code`, *bold*, _em_, xrefs."""
    if not text:
        return ""
    text = str(text)
    out, para, lst, table, note = [], [], None, None, False

    def inline(s):
        s = esc(s)
        s = re.sub(r"&amp;(ne|le|ge|lt|gt|amp|times|rarr|larr|mdash|ndash|hellip|#\d+);", r"&\1;", s)
        s = re.sub(r'\[when,\s*&quot;(.+?)&quot;\]', r"<i>When \1:</i>", s)
        s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
        s = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", r"<b>\1</b>", s)
        s = re.sub(r"(?<![\w_])_([^_\n]+)_(?![\w_])", r"<em>\1</em>", s)
        s = re.sub(r"&lt;&lt;([^,&]+?)(?:,\s*([^&]+?))?&gt;&gt;", lambda m: esc(html.unescape(m.group(2) or m.group(1))), s)
        s = re.sub(r"(https?://[^\s\[<]+)\[([^\]]*)\]", lambda m: f'<a href="{m.group(1)}" target="_blank" rel="noopener">{m.group(2) or m.group(1)}</a>', s)
        s = re.sub(r"link:([^\s\[]+)\[([^\]]*)\]", r"\2", s)
        if link:
            s = link(s)
        return s

    def flush():
        nonlocal para, lst
        if para:
            out.append("<p>" + inline(" ".join(para)) + "</p>")
            para = []
        if lst:
            tag, items = lst
            out.append(f"<{tag}>" + "".join(f"<li>{inline(i)}</li>" for i in items) + f"</{tag}>")
            lst = None

    for raw in text.splitlines():
        ln = raw.rstrip()
        s = ln.strip()
        if table is not None:
            if s == "|===":
                rows = [r for r in table if r]
                out.append("<table class='tbl xt'>" + "".join("<tr>" + "".join(f"<td>{inline(c.strip())}</td>" for c in r) + "</tr>" for r in rows) + "</table>")
                table = None
            elif s.startswith("|"):
                table.append([c for c in s[1:].split("|")])
            elif s and table:
                table[-1][-1] += " " + s
            continue
        if s == "|===":
            flush()
            table = []
            continue
        if s.startswith(("[NOTE]", "[TIP]", "[IMPORTANT]", "[WARNING]", "[CAUTION]")):
            flush()
            continue
        if s == "====":
            flush()
            out.append("</div>" if note else "<div class='note'>")
            note = not note
            continue
        if s.startswith(("include::", "[source", "----", "[[", "ifdef::", "endif::", "ifndef::", ":")) and not s.startswith(": "):
            continue
        m = re.match(r"^(\*+|-|\.+)\s+(.*)$", s)
        if m:
            if para:
                flush()
            tag = "ol" if m.group(1).startswith(".") else "ul"
            if lst is None or lst[0] != tag:
                flush()
                lst = (tag, [])
            lst[1].append(m.group(2))
            continue
        if not s:
            flush()
            continue
        if lst is not None and raw.startswith(("  ", "\t")):
            lst[1][-1] += " " + s
            continue
        if lst is not None:
            flush()
        para.append(s)
    flush()
    if note:
        out.append("</div>")
    return "".join(out)

# ---------------------------------------------------------------- data loading

def load_yaml_dir(sub, kind):
    out = {}
    for p in glob.glob(os.path.join(UDB, sub, "**", "*.yaml"), recursive=True):
        try:
            d = yaml.safe_load(open(p))
        except Exception:
            continue
        if isinstance(d, dict) and d.get("kind") == kind and d.get("name"):
            d["_file"] = os.path.relpath(p, UDB)
            out[d["name"]] = d
    return out


def ext_state(e):
    vs = e.get("versions") or []
    if not vs:
        return "development"
    order = {"ratified": 3, "frozen": 2, "development": 1}
    return max((v.get("state") or "development" for v in vs), key=lambda s: order.get(s, 0))


def parse_location(loc):
    """'12|6-2' -> [(12,12),(6,2)] (msb, lsb) segments, MSB-first in the field's value."""
    segs = []
    for part in str(loc).split("|"):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-")
            segs.append((int(a), int(b)))
        elif part.isdigit():
            segs.append((int(part), int(part)))
    return segs


def defined_by(d, link):
    """Render a definedBy / requirements tree."""
    if d is None:
        return ""
    if isinstance(d, str):
        return link(d)
    if isinstance(d, list):
        return ", ".join(defined_by(x, link) for x in d)
    if not isinstance(d, dict):
        return esc(d)
    if "name" in d and len(d) <= 2:
        v = d.get("version")
        return link(d["name"]) + (f" <span class='sub'>{esc(v)}</span>" if v else "")
    if "extension" in d:
        return defined_by(d["extension"], link)
    if "xlen" in d:
        return f"RV{esc(d['xlen'])}"
    for k, sep in (("allOf", " and "), ("anyOf", " or "), ("oneOf", " or (exclusive) "), ("noneOf", " nor ")):
        if k in d:
            inner = sep.join(defined_by(x, link) for x in d[k])
            return ("not " if k == "noneOf" else "") + (f"({inner})" if len(d[k]) > 1 else inner)
    if "not" in d:
        return "not " + defined_by(d["not"], link)
    if "if" in d and "then" in d:
        return f"if {defined_by(d['if'], link)} then {defined_by(d['then'], link)}"
    return esc(json.dumps(d)[:200])


def ext_names(d, acc=None):
    acc = set() if acc is None else acc
    if isinstance(d, dict):
        if isinstance(d.get("name"), str) and set(d) <= {"name", "version"}:
            acc.add(d["name"])
        for v in d.values():
            ext_names(v, acc)
    elif isinstance(d, list):
        for v in d:
            ext_names(v, acc)
    return acc


def load_opcodes(known):
    """Instructions from riscv-opcodes not covered by the UDB (by name), with their extension file and encoding."""
    arg = {}
    for row in csv.reader(open(os.path.join(OPC, "arg_lut.csv"))):
        if len(row) >= 3:
            arg[row[0].strip().strip('"')] = (int(row[1]), int(row[2]))
    out = {}
    for p in sorted(glob.glob(os.path.join(OPC, "extensions", "**", "rv*"), recursive=True)):
        if os.path.isdir(p):
            continue
        rel = os.path.relpath(p, os.path.join(OPC, "extensions"))
        unrat = rel.startswith("unratified/")
        fname = os.path.basename(p)
        m = re.match(r"rv(32|64|128)?_(.+)$", fname)
        xlen, ext = (m.group(1), m.group(2)) if m else (None, fname)
        ext = ext.upper() if len(ext) == 1 else ext[0].upper() + ext[1:]
        for ln in open(p):
            ln = ln.split("#")[0].strip()
            if not ln or ln.startswith("$"):
                continue
            toks = ln.split()
            name = toks[0].replace("_", ".")
            if name.lower() in known or name in out:
                if name in out:
                    out[name]["exts"].add(ext)
                continue
            width = 32
            fixed, fields = [], []
            for t in toks[1:]:
                mm = re.match(r"^(\d+)(?:\.\.(\d+))?=(\w+)$", t)
                if mm:
                    hi = int(mm.group(1)); lo = int(mm.group(2) or hi)
                    fixed.append((hi, lo, int(mm.group(3), 0)))
                elif t in arg:
                    fields.append((t, [arg[t]]))
            if fixed and max(h for h, _, _ in fixed) <= 15 and all(max(s[0] for s in segs) <= 15 for _, segs in fields):
                width = 16
            out[name] = {"name": name, "exts": {ext}, "xlen": xlen, "unratified": unrat, "fixed": fixed, "fields": fields,
                         "width": width, "file": rel, "args": [t for t in toks[1:] if t in arg]}
    return out

# ---------------------------------------------------------------- encodings

def enc_from_udb(e):
    """[(label, width, bits[], names[], fields[(name, segs, extra)])] for each RV32/RV64 variant (merged if identical)."""
    variants = []
    src = e.get("encoding") or {}
    items = [("", src)] if "match" in src else [(k, src[k]) for k in ("RV32", "RV64") if isinstance(src.get(k), dict)]
    for label, v in items:
        match = v.get("match") or ""
        w = len(match)
        bits = ["x"] * w
        for i, c in enumerate(match):
            if c in "01":
                bits[w - 1 - i] = c
        names = [None] * w
        fields = []
        for var in v.get("variables") or []:
            segs = parse_location(var.get("location"))
            for hi, lo in segs:
                for b in range(lo, hi + 1):
                    if 0 <= b < w:
                        names[b] = var.get("name")
            extra = {k: var[k] for k in ("not", "sign_extend", "left_shift", "alias") if k in var}
            fields.append((var.get("name"), segs, extra))
        variants.append([label, w, bits, names, fields])
    if len(variants) == 2 and variants[0][2:4] == variants[1][2:4]:
        variants = [["", *variants[0][1:]]]
    return variants


def enc_from_opcodes(o):
    w = o["width"]
    bits, names = ["x"] * w, [None] * w
    for hi, lo, val in o["fixed"]:
        for b in range(lo, hi + 1):
            if b < w:
                bits[b] = "1" if (val >> (b - lo)) & 1 else "0"
    fields = []
    for n, segs in o["fields"]:
        for hi, lo in segs:
            for b in range(lo, hi + 1):
                if b < w:
                    names[b] = n
        fields.append((n, segs, {}))
    return [["", w, bits, names, fields]]


def enc_table(w, bits, names):
    rows = []
    for hi in range(w - 1, -1, -32):
        lo = max(0, hi - 31)
        cols = hi - lo + 1
        n1 = "".join(f"<td>{b}</td>" for b in range(hi, lo - 1, -1))
        rn, rb = [], []
        b = hi
        while b >= lo:
            n = names[b]
            e = b
            if n is not None:
                while e - 1 >= lo and names[e - 1] == n:
                    e -= 1
            span = b - e + 1
            rn.append(f'<td class="nm" colspan="{span}" title="{esc(n)} [{b}:{e}]">{esc(n)}</td>' if n else f"<td colspan='{span}'></td>")
            for x in range(b, e - 1, -1):
                rb.append(f'<td class="fx">{bits[x]}</td>' if bits[x] in "01" else "<td></td>")
            b = e - 1
        rows.append(f'<tr class="bn">{n1}</tr><tr>{"".join(rn)}</tr><tr>{"".join(rb)}</tr>')
        cw = cols
    return f'<div class="encw"><table class="enc" style="max-width:{34 * cw}px"><colgroup>{"<col>" * cw}</colgroup>{"".join(rows)}</table></div>'


def mask_match(w, bits):
    m = v = 0
    for b in range(w):
        if bits[b] in "01":
            m |= 1 << b
            if bits[b] == "1":
                v |= 1 << b
    return m, v

# ---------------------------------------------------------------- spec PDF sections

def spec_sections(pdf_txt):
    """[(page, number, title)] of numbered headings in the spec PDF text (TOC pages skipped)."""
    if not os.path.exists(pdf_txt):
        return []
    pages = open(pdf_txt, errors="replace").read().split("\f")
    out = []
    for i, pg in enumerate(pages, 1):
        if re.search(r"\.{5,}\s*\d+\s*$", pg, re.M) and i < 40:      # table of contents
            continue
        for ln in pg.splitlines():
            m = re.match(r"^\s*(\d+(?:\.\d+){0,3})\.\s+(\S.{2,140}?)\s*$", ln)
            if m and not re.search(r"\s\d+$", m.group(2)) and len(m.group(1)) < 12:
                out.append((i, m.group(1), m.group(2)))
    return out

# ---------------------------------------------------------------- page chrome

CSS_EXTRA = """
.st{display:inline-block;font:700 11px var(--mono);padding:1px 7px;border-radius:999px;border:1px solid var(--line);text-transform:uppercase;letter-spacing:.03em;vertical-align:middle}
.st.ok{background:#e3f4e6;color:#1d6b2c;border-color:#b8e0c0}.st.fz{background:#e5eefb;color:#2a4f9a;border-color:#bccdf0}
.st.dev{background:#fff1dc;color:#8a5200;border-color:#f0d2a3}.st.un{background:#f1f1f3;color:#6b6b70}
@media (prefers-color-scheme:dark){.st.ok{background:#173322;color:#8fdca2;border-color:#24543a}.st.fz{background:#18284a;color:#a8c1f5;border-color:#2b4170}
.st.dev{background:#3a2a10;color:#f0c27a;border-color:#5a4318}.st.un{background:#232428;color:#9a9aa2}}
"""


class Site:
    def __init__(self, out, footer):
        self.out, self.footer = out, footer

    def page(self, rel, title, body, extra_js=""):
        depth = rel.count("/")
        root = "../" * depth
        doc = f"""<!doctype html><html lang="en" data-root="{root}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)} · riscv-ref</title>
<link rel="stylesheet" href="{root}style.css"><link rel="icon" href="/favicon.png"></head><body>
<header><div class="bar"><a class="brand" href="{root}index.html">riscv-ref</a>
<div class="sbox"><input id="q" type="search" placeholder="Search instructions, CSRs, fields, extensions…  ( / )" autocomplete="off" spellcheck="false" autocapitalize="off"><div id="res"></div></div>
<nav class="links"><a href="{root}decode.html">decode</a><a href="{root}index.html#extensions">extensions</a><a href="{root}manuals.html">manuals</a></nav></div></header>
<main>{body.replace('@@ROOT@@', root)}</main><footer>{self.footer.replace('@@ROOT@@', root)}</footer>
<script src="{root}search-index.js"></script><script src="{root}search.js"></script>{extra_js}</body></html>"""
        p = os.path.join(self.out, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w").write(doc)


DECODE_JS = r"""
// Decode a RISC-V instruction word: 16-bit if the low two bits aren't 11, else 32-bit.
(function(){
  var R=document.documentElement.getAttribute('data-root')||'';
  var inp=document.getElementById('hex'),out=document.getElementById('decout');if(!inp||!window.RVREF_DECODE)return;
  var D=window.RVREF_DECODE;
  function esc(s){return String(s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
  function run(){
    var s=inp.value.trim().replace(/^0x/i,'').replace(/[\s_]/g,'');
    if(!/^[0-9a-f]{1,8}$/i.test(s)){out.innerHTML=s?'<p class="sub">enter a 16- or 32-bit hex word, e.g. 00b50533 or 0505</p>':'';return;}
    var w=parseInt(s,16)>>>0, width=((w&3)===3)?32:16; if(width===16) w=w&0xffff;
    var hits=[];
    for(var i=0;i<D.length;i++){var d=D[i];if(d[0]!==width)continue;if(((w&d[1])>>>0)===d[2])hits.push(d);}
    hits.sort(function(a,b){return b[7]-a[7]||a[8]-b[8];});
    var bin=w.toString(2);while(bin.length<width)bin='0'+bin;
    var h='<p class="mono">'+width+'-bit: 0x'+w.toString(16)+' = '+bin.replace(/(.{4})/g,'$1 ').trim()+'</p>';
    if(!hits.length)h+='<p>No known encoding matches.</p>';
    for(var j=0;j<hits.length&&j<12;j++){var d=hits[j],f='';
      for(var k=0;k<d[5].length;k++){var fl=d[5][k],v=0,nb=0;
        for(var q=0;q<fl[1].length;q++){var hi=fl[1][q][0],lo=fl[1][q][1],n=hi-lo+1;v=(v*Math.pow(2,n))+((w>>>lo)&((1<<n)-1));nb+=n;}
        f+='<span class="pill">'+esc(fl[0])+'='+v+'</span>';}
      h+='<div class="card"><div><a class="mono" href="'+R+d[4]+'">'+esc(d[3])+'</a> <span class="sub">'+esc(d[6])+' · '+d[7]+' fixed bits</span></div>'+f+'</div>';}
    if(hits.length>12)h+='<p class="sub">'+(hits.length-12)+' more, less specific</p>';
    out.innerHTML=h;
  }
  inp.addEventListener('input',run);run();
})();
"""

# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "site"))
    a = ap.parse_args()
    t0 = time.time()
    import assets as armb                              # CSS + search script

    insts = load_yaml_dir("inst", "instruction")
    csrs = load_yaml_dir("csr", "csr")
    exts = load_yaml_dir("ext", "extension")
    opc = load_opcodes({n.lower() for n in insts})
    udb_rev, opc_rev = git_rev(os.path.join(ROOT, "udb")), git_rev(OPC)
    spec_pdf = sorted(glob.glob(os.path.join(SPEC_DIR, "RISC-V ISA Manual (*).pdf")))
    spec_pdf = spec_pdf[-1] if spec_pdf else None
    sections = spec_sections(os.path.join(ROOT, "pdf", "spec.txt")) if spec_pdf else []
    spec_href = ("@@ROOT@@pdf/" + urllib.parse.quote(os.path.basename(spec_pdf))) if spec_pdf else None

    tmp = a.out + ".tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    footer = (f"Built {time.strftime('%Y-%m-%d')} from RISC-V Unified Database <b>{esc(udb_rev)}</b> (BSD-3-Clause-Clear) and "
              f"riscv-opcodes <b>{esc(opc_rev)}</b> (BSD-3)" + (f"; spec: <a href='{spec_href}'>{esc(os.path.basename(spec_pdf)[:-4])}</a> (CC-BY-4.0)" if spec_pdf else "") +
              ".")
    site = Site(tmp, footer)

    # extension status: UDB versions, or "unratified" for opcodes-only extensions
    estate = {n: ext_state(e) for n, e in exts.items()}
    for o in opc.values():
        for x in o["exts"]:
            if x not in exts:
                estate.setdefault(x, "unratified" if o["unratified"] else "ratified")
    ext_url = lambda n: f"ext/{safe(n)}.html"
    insn_url = lambda n: f"insn/{safe(n)}.html"
    csr_url = lambda n: f"csr/{safe(n)}.html"

    def badge(state):
        return f"<span class='st {STATE_CLASS.get(state, 'un')}'>{esc(state)}</span>"

    def elink(depth):
        pre = "../" * depth
        def f(n):
            st = estate.get(n)
            if n in exts or st:
                return f'<a href="{pre}{ext_url(n)}">{esc(n)}</a>'
            return esc(n)
        return f

    # spec section pages for extensions and CSRs
    ext_page, csr_page = {}, {}
    for n in list(exts) + [x for x in estate if x not in exts]:
        pat = re.compile(r'(?<![A-Za-z0-9])"?' + re.escape(n) + r'"?(?![A-Za-z0-9])') if len(n) > 1 else re.compile(r'"' + re.escape(n) + r'"')
        for pg, num, title in sections:
            if pat.search(title) and ("xtension" in title or len(n) > 1):
                ext_page[n] = pg
                break
    for pg, num, title in sections:
        for w in re.findall(r"[a-z][a-z0-9]{2,}", title):
            if w in csrs and w not in csr_page:
                csr_page[w] = pg

    def spec_link(pg, label="spec"):
        return f'<a href="{spec_href}#page={pg}" target="_blank" rel="noopener">📄 {esc(label)} p.{pg}</a>' if (spec_href and pg) else ""

    # inline linker for descriptions: CSR and instruction names in <code> become links
    def text_linker(depth):
        pre = "../" * depth
        def f(s):
            def code(m):
                w = html.unescape(m.group(1))
                base = w.split(".")[0]
                if w in csrs:
                    return f'<a href="{pre}{csr_url(w)}"><code>{m.group(1)}</code></a>'
                if base in csrs and "." in w:
                    return f'<a href="{pre}{csr_url(base)}"><code>{m.group(1)}</code></a>'
                if w.lower() in insts:
                    return f'<a href="{pre}{insn_url(w.lower())}"><code>{m.group(1)}</code></a>'
                return m.group(0)
            return re.sub(r"<code>([^<]+)</code>", code, s)
        return f

    search, dec = [], []
    KINDS = ["insn", "csr", "field", "ext"]
    ext_insns, ext_csrs = defaultdict(set), defaultdict(set)

    # ---- instructions (UDB)
    for n, e in sorted(insts.items()):
        link = elink(1)
        es = sorted(ext_names(e.get("definedBy")))
        for x in es:
            ext_insns[x].add(n)
        st = max((estate.get(x, "ratified") for x in es), key=lambda s: {"ratified": 0, "frozen": 1, "development": 2, "unratified": 3}.get(s, 0)) if es else "ratified"
        variants = enc_from_udb(e)
        parts = [f"<h1>{esc(n)}</h1><div class='lead'>{esc(e.get('long_name'))}</div>",
                 f"<div class='sub'>{badge(st)} · defined by {defined_by(e.get('definedBy'), link)}"
                 + (" · " + spec_link(ext_page.get(es[0]), "spec") if es and ext_page.get(es[0]) else "") + "</div>",
                 f"<div class='syntax'>{esc(n)} {esc(e.get('assembly') or '')}</div>",
                 f"<div class='prose'>{adoc(e.get('description'), text_linker(1))}</div>", "<h2>Encoding</h2>"]
        for label, w, bits, names, fields in variants:
            m, v = mask_match(w, bits)
            fl = "".join(f"<span class='pill'>{esc(fn)} [{'|'.join(f'{h}:{l}' if h != l else str(h) for h, l in segs)}]"
                         + "".join(f" {esc(k)}={esc(val)}" for k, val in extra.items()) + "</span>" for fn, segs, extra in fields)
            parts.append(f"<div class='card'>{('<h3>' + esc(label) + '</h3>') if label else ''}{enc_table(w, bits, names)}"
                         f"<div class='sub mono'>{w}-bit · mask 0x{m:0{w // 4}x} · match 0x{v:0{w // 4}x}</div><div>{fl}</div></div>")
            dec.append([w, m, v, n + (f" ({label})" if label else ""), insn_url(n), [[fn, [list(s) for s in segs]] for fn, segs, _ in fields],
                        ", ".join(es), bin(m).count("1"), 0])
        if e.get("access"):
            acc = e["access"]
            parts.append("<h2>Access</h2><table class='tbl'><tr>" + "".join(f"<th>{esc(k.upper())}</th>" for k in acc) + "</tr><tr>" +
                         "".join(f"<td class='mono'>{esc(v)}</td>" for v in acc.values()) + "</tr></table>")
            if e.get("access_detail"):
                parts.append(f"<div class='prose'>{adoc(e['access_detail'])}</div>")
        if e.get("operation()"):
            parts.append(f"<h2>Operation</h2><pre class='syntax'>{esc(e['operation()'].strip())}</pre>")
        if e.get("pseudoinstructions"):
            parts.append("<h2>Pseudoinstructions</h2><table class='tbl'>" + "".join(
                f"<tr><td class='mono'>{esc(p.get('to'))}</td><td class='mono sub'>when {esc(p.get('when'))}</td></tr>" for p in e["pseudoinstructions"] if isinstance(p, dict)) + "</table>")
        if e.get("hints"):
            hs = [re.sub(r".*/([^/]+)\.yaml.*", r"\1", h.get("$ref", "")) for h in e["hints"] if isinstance(h, dict)]
            parts.append("<h2>Hints</h2>" + " ".join(f'<a class="pill" href="{safe(h)}.html">{esc(h)}</a>' for h in hs if h))
        if e.get("data_independent_timing") is not None:
            parts.append(f"<div class='sub' style='margin-top:12px'>Data-independent timing: <b>{'yes' if e['data_independent_timing'] else 'no'}</b></div>")
        site.page(insn_url(n), f"{n} — {e.get('long_name')}", "".join(parts))
        search.append([0, n, f"{e.get('long_name')} · {', '.join(es)} · {st}", insn_url(n)])

    # ---- instructions only in riscv-opcodes (mostly unratified)
    for n, o in sorted(opc.items()):
        for x in o["exts"]:
            ext_insns[x].add(n)
        st = "unratified" if o["unratified"] else "ratified"
        (label, w, bits, names, fields), = enc_from_opcodes(o)
        m, v = mask_match(w, bits)
        link = elink(1)
        parts = [f"<h1>{esc(n)}</h1><div class='sub'>{badge(st)} · extension {', '.join(link(x) for x in sorted(o['exts']))}"
                 f"{(' · RV' + o['xlen'] + ' only') if o['xlen'] else ''} · from riscv-opcodes <code>{esc(o['file'])}</code></div>",
                 f"<div class='syntax'>{esc(n)} {esc(', '.join(o['args']))}</div>",
                 "<p class='sub'>Encoding only: this instruction isn't in the RISC-V Unified Database yet, so there's no description or pseudocode.</p>",
                 f"<h2>Encoding</h2><div class='card'>{enc_table(w, bits, names)}<div class='sub mono'>{w}-bit · mask 0x{m:0{w // 4}x} · match 0x{v:0{w // 4}x}</div>"
                 + "".join(f"<span class='pill'>{esc(fn)} [{'|'.join(f'{h}:{l}' for h, l in segs)}]</span>" for fn, segs, _ in fields) + "</div>"]
        site.page(insn_url(n), n, "".join(parts))
        search.append([0, n, f"{', '.join(sorted(o['exts']))} · {st} (riscv-opcodes)", insn_url(n)])
        dec.append([w, m, v, n, insn_url(n), [[fn, [list(s) for s in segs]] for fn, segs, _ in fields], ", ".join(sorted(o["exts"])), bin(m).count("1"), 1])

    # ---- CSRs
    def csr_layouts(c):
        """[(label, width, [(field, hi, lo, f)])] for RV32 / RV64 (identical layouts merged)."""
        L = str(c.get("length"))
        widths = [("", int(L))] if L.isdigit() else [("RV64", 64), ("RV32", 32)]
        out = []
        for label, w in widths:
            fl = []
            for fn, f in (c.get("fields") or {}).items():
                loc = f.get("location_rv64" if w == 64 else "location_rv32", f.get("location"))
                if loc is None:
                    continue
                for hi, lo in parse_location(loc):
                    if hi < w:
                        fl.append((fn, hi, lo, f))
            out.append((label, w, fl))
        if len(out) == 2 and [(x[0], x[1], x[2]) for x in out[0][2] if x[1] < 32] == [(x[0], x[1], x[2]) for x in out[1][2]] and all(x[1] < 32 for x in out[0][2]):
            out = [("", 32, out[1][2])]
        return out

    for n, c in sorted(csrs.items()):
        link = elink(1)
        es = sorted(ext_names(c.get("definedBy")))
        for x in es:
            ext_csrs[x].add(n)
        st = max((estate.get(x, "ratified") for x in es), key=lambda s: {"ratified": 0, "frozen": 1, "development": 2, "unratified": 3}.get(s, 0)) if es else "ratified"
        addr = c.get("address")
        kv = [("Address", f"<span class='mono'>0x{addr:03x}</span>" if isinstance(addr, int) else esc(addr)),
              ("Privilege", esc(c.get("priv_mode"))), ("Length", esc(c.get("length"))), ("Writable", "yes" if c.get("writable") else "no"),
              ("Defined by", defined_by(c.get("definedBy"), link))]
        if c.get("indirect_address") is not None:
            kv.append(("Indirect", f"<span class='mono'>address 0x{c['indirect_address']:x}, slot {esc(c.get('indirect_slot'))}</span>" if isinstance(c.get("indirect_address"), int) else esc(c.get("indirect_address"))))
        if c.get("virtual_address") is not None:
            kv.append(("Virtual address", f"<span class='mono'>0x{c['virtual_address']:03x}</span>" if isinstance(c["virtual_address"], int) else esc(c["virtual_address"])))
        sp = spec_link(csr_page.get(n))
        parts = [f"<h1>{esc(n)}</h1><div class='lead'>{esc(c.get('long_name'))}</div><div class='sub'>{badge(st)} · CSR{(' · ' + sp) if sp else ''}</div>",
                 "<table class='kv'>" + "".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in kv) + "</table>",
                 f"<div class='prose'>{adoc(c.get('description'), text_linker(1))}</div>"]
        for label, w, fl in csr_layouts(c):
            owner = [None] * w
            for fn, hi, lo, f in fl:
                for b in range(lo, hi + 1):
                    owner[b] = fn
            names = [o for o in owner]
            bits = ["x"] * w
            parts.append(f"<h2>Fields{(' · ' + label) if label else ''} · {w} bits</h2>" + enc_table(w, bits, names).replace(
                'class="nm"', 'class="nm"'))
        rows = []
        for fn, f in (c.get("fields") or {}).items():
            locs = []
            if "location" in f:
                locs.append(str(f["location"]))
            if "location_rv32" in f:
                locs.append(f"RV32 {f['location_rv32']}")
            if "location_rv64" in f:
                locs.append(f"RV64 {f['location_rv64']}")
            typ = f.get("type") if "type" in f else ("(depends on configuration)" if "type()" in f else "")
            rv = f.get("reset_value") if "reset_value" in f else ("(see reset_value())" if "reset_value()" in f else "")
            det = (f"<div class='lead' style='font-size:13px'>{esc(f.get('long_name'))}</div>" if f.get("long_name") else "") + adoc(f.get("description"), text_linker(1))
            if f.get("definedBy"):
                det += f"<div class='sub'>defined by {defined_by(f['definedBy'], link)}</div>"
            for k in ("type()", "reset_value()", "sw_write(csr_value)"):
                if f.get(k):
                    det += f"<details><summary class='sub'>{esc(k)}</summary><pre class='syntax'>{esc(str(f[k]).strip())}</pre></details>"
            rows.append(f"<tr id='f-{esc(fn)}'><td class='mono'>{esc(', '.join(locs))}</td><td class='mono'><b>{esc(fn)}</b></td>"
                        f"<td class='mono'>{esc(typ)}</td><td class='mono'>{esc(rv)}</td><td class='prose'>{det}</td></tr>")
            search.append([2, f"{n}.{fn}", f"{f.get('long_name') or ''} · CSR field", csr_url(n) + f"#f-{fn}"])
        if rows:
            parts.append("<h2>Field details</h2><table class='tbl'><tr><th>Bits</th><th>Field</th><th>Type</th><th>Reset</th><th>Description</th></tr>" + "".join(rows) + "</table>")
        if c.get("sw_read()"):
            parts.append(f"<details><summary class='sub'>sw_read()</summary><pre class='syntax'>{esc(str(c['sw_read()']).strip())}</pre></details>")
        site.page(csr_url(n), f"{n} — {c.get('long_name')}", "".join(parts))
        search.append([1, n, f"{c.get('long_name')} · CSR 0x{addr:03x}" if isinstance(addr, int) else f"{c.get('long_name')} · CSR", csr_url(n)])

    # ---- extensions
    for n in sorted(estate, key=str.lower):
        e = exts.get(n) or {}
        link = elink(1)
        st = estate[n]
        sp = spec_link(ext_page.get(n))
        parts = [f"<h1>{esc(n)}</h1><div class='lead'>{esc(e.get('long_name') or '')}</div>"
                 f"<div class='sub'>{badge(st)}{(' · ' + esc(e.get('type'))) if e.get('type') else ''}{(' · ' + sp) if sp else ''}</div>"]
        if e.get("description"):
            parts.append(f"<div class='prose'>{adoc(e['description'], text_linker(1))}</div>")
        elif not e:
            parts.append("<p class='sub'>Known only from riscv-opcodes (no entry in the RISC-V Unified Database yet).</p>")
        if e.get("versions"):
            parts.append("<h2>Versions</h2><table class='tbl'><tr><th>Version</th><th>State</th><th>Ratified</th><th>Links</th></tr>" + "".join(
                f"<tr><td class='mono'>{esc(v.get('version'))}</td><td>{badge(v.get('state') or '?')}</td><td>{esc(v.get('ratification_date') or '')}</td>"
                f"<td>{' '.join(f'<a href={esc(r.get(chr(117)+chr(114)+chr(108)))} target=_blank rel=noopener>repo</a>' for r in v.get('repositories') or [] if isinstance(r, dict))}"
                f"{(' <a href=' + esc(v['url']) + ' target=_blank rel=noopener>spec</a>') if v.get('url') else ''}</td></tr>" for v in e["versions"]) + "</table>")
        if e.get("requirements"):
            parts.append(f"<h2>Requires</h2><div>{defined_by(e['requirements'], link)}</div>")
        if ext_insns.get(n):
            parts.append(f"<h2>Instructions ({len(ext_insns[n])})</h2><div class='cols'>" + "".join(
                f'<a href="../{insn_url(i)}">{esc(i)} <span class="op">{esc((insts.get(i) or {}).get("long_name") or "")}</span></a>' for i in sorted(ext_insns[n])) + "</div>")
        if ext_csrs.get(n):
            parts.append(f"<h2>CSRs ({len(ext_csrs[n])})</h2><div class='cols'>" + "".join(
                f'<a href="../{csr_url(x)}">{esc(x)} <span class="op">{esc(csrs[x].get("long_name") or "")}</span></a>' for x in sorted(ext_csrs[n])) + "</div>")
        contrib = [c.get("name") for v in e.get("versions") or [] for c in v.get("contributors") or [] if isinstance(c, dict)]
        if contrib:
            parts.append(f"<details><summary class='sub'>Contributors ({len(contrib)})</summary><p class='sub'>{esc(', '.join(contrib))}</p></details>")
        site.page(ext_url(n), f"{n} — {e.get('long_name') or 'extension'}", "".join(parts))
        search.append([3, n, f"{e.get('long_name') or ''} · {st} · {len(ext_insns.get(n, ()))} insns", ext_url(n)])

    # ---- index
    def ext_sort(n):
        base = "IEMAFDQCBHVPS"
        return (0 if len(n) == 1 else 1, base.index(n) if n in base else 99, n.lower())
    body = [f"<h1>RISC-V reference</h1><div class='sub'>{len(insts)} instructions from the Unified Database + {len(opc)} more from riscv-opcodes, "
            f"{len(csrs)} CSRs, {len(estate)} extensions. Status: {badge('ratified')} {badge('frozen')} {badge('development')} {badge('unratified')}. "
            f"Press <span class='kbd'>/</span> to search, or <a href='decode.html'>decode</a> a hex word.</div>",
            f"<h2 id='extensions'>Extensions ({len(estate)})</h2>"]
    for stname in ("ratified", "frozen", "development", "unratified"):
        items = sorted([n for n in estate if estate[n] == stname], key=ext_sort)
        if items:
            body.append(f"<details {'open' if stname != 'unratified' else ''}><summary><h3 style='display:inline'>{badge(stname)} {len(items)}</h3></summary><div class='cols'>" + "".join(
                f'<a href="{ext_url(n)}">{esc(n)} <span class="op">{esc((exts.get(n) or {}).get("long_name") or "")}</span></a>' for n in items) + "</div></details>")
    body.append(f"<h2>Instructions by extension</h2>")
    for n in sorted(ext_insns, key=ext_sort):
        body.append(f"<details><summary><span class='mono'><b>{esc(n)}</b></span> {badge(estate.get(n, 'ratified'))} <span class='sub'>{len(ext_insns[n])} · {esc((exts.get(n) or {}).get('long_name') or '')}</span></summary><div class='cols'>" + "".join(
            f'<a href="{insn_url(i)}">{esc(i)}</a>' for i in sorted(ext_insns[n])) + "</div></details>")
    by_mode = defaultdict(list)
    for n, c in csrs.items():
        by_mode[str(c.get("priv_mode"))].append(n)
    body.append("<h2>CSRs</h2>")
    for mode in sorted(by_mode, key=lambda m: "UVSMD".find(m[:1]) if m[:1] in "UVSMD" else 9):
        body.append(f"<details open><summary><h3 style='display:inline'>{esc(mode)}-mode ({len(by_mode[mode])})</h3></summary><div class='cols'>" + "".join(
            f'<a href="{csr_url(n)}">{esc(n)} <span class="op">0x{csrs[n]["address"]:03x}</span></a>' if isinstance(csrs[n].get("address"), int) else f'<a href="{csr_url(n)}">{esc(n)}</a>'
            for n in sorted(by_mode[mode])) + "</div></details>")
    site.page("index.html", "RISC-V reference", "".join(body))

    # ---- decoder, manuals, assets
    with open(os.path.join(tmp, "decode-data.js"), "w") as f:
        f.write("window.RVREF_DECODE=" + json.dumps(dec, separators=(",", ":")) + ";")
    site.page("decode.html", "Decode", """<h1>Decode a RISC-V instruction</h1>
<div class="dec"><input id="hex" placeholder="e.g. 00b50533 or 0505" autofocus autocomplete="off" spellcheck="false"></div>
<p class="sub">16-bit (compressed) if the low two bits aren't 11, otherwise 32-bit. Matches the fixed bits of every known encoding, most specific first.
RV32/RV64 variants are listed separately.</p><div id="decout"></div>""", '<script src="decode-data.js"></script><script src="decode.js"></script>')
    # manuals: the ISA manual + the non-ISA specs (specs.py), grouped
    specs_json = os.path.join(ROOT, "pdf", "specs.json")
    specs = json.load(open(specs_json)) if os.path.exists(specs_json) else []
    groups = {}
    if spec_pdf:
        groups["Instruction set"] = [{"label": "The RISC-V Instruction Set Manual (unprivileged + privileged)", "file": os.path.basename(spec_pdf),
                                      "size": os.path.getsize(spec_pdf), "tag": "", "draft": False}]
    for d in specs:
        groups.setdefault(d["group"], []).append(d)
    rows = "".join(f"<tr><th colspan='3' style='padding-top:14px'>{esc(g)}</th></tr>" + "".join(
        f"<tr><td><a href='@@ROOT@@pdf/{urllib.parse.quote(d['file'])}' target='_blank' rel='noopener'>📄 {esc(d['label'])}</a>"
        f"{(' <span class=sub>' + esc(d['asset'][:-4]) + '</span>') if d.get('asset') and len(ds) > 1 or (d.get('asset') or '').startswith('rvb') else ''}</td>"
        f"<td class='mono'>{esc(d.get('tag') or '')}{(' ' + badge('development').replace('development', 'draft')) if d.get('draft') else ''}</td>"
        f"<td class='mono'>{max(1, round(d['size'] / 1e6))} MB</td></tr>" for d in ds) for g, ds in groups.items())
    site.page("manuals.html", "Manuals", f"""<h1>Manuals</h1><p class='sub'>Official RISC-V International specifications (latest releases; openly licensed).
Open in your browser's PDF viewer; extension and CSR pages link into the ISA manual (📄 p.N).{(' ' + esc(os.environ['MANUALS_NOTE'])) if os.environ.get('MANUALS_NOTE') else ''}</p>
<table class='tbl'>{rows}</table>""")
    with open(os.path.join(tmp, "search-index.js"), "w") as f:
        f.write("window.ARMREF_INDEX=" + json.dumps({"k": KINDS, "e": search}, separators=(",", ":")) + ";")
    open(os.path.join(tmp, "style.css"), "w").write(armb.CSS + CSS_EXTRA)
    open(os.path.join(tmp, "search.js"), "w").write(armb.SEARCH_JS)
    open(os.path.join(tmp, "decode.js"), "w").write(DECODE_JS)
    json.dump({"udb": udb_rev, "opcodes": opc_rev, "spec": os.path.basename(spec_pdf) if spec_pdf else None, "built": time.strftime("%F %T"),
               "counts": {"udb_instructions": len(insts), "opcodes_only": len(opc), "csrs": len(csrs), "extensions": len(estate), "search": len(search),
                          "ext_with_spec_page": len(ext_page), "csr_with_spec_page": len(csr_page)}}, open(os.path.join(tmp, "build-info.json"), "w"), indent=1)

    if os.path.isdir(SPEC_DIR):                       # so pages' pdf/ links work with any static server
        os.symlink(SPEC_DIR, os.path.join(tmp, "pdf"))
    old = a.out + ".old"
    shutil.rmtree(old, ignore_errors=True)
    if os.path.exists(a.out):
        os.rename(a.out, old)
    os.rename(tmp, a.out)
    shutil.rmtree(old, ignore_errors=True)
    print(f"built riscv-ref: {len(insts)} UDB + {len(opc)} opcodes-only instructions, {len(csrs)} CSRs, {len(estate)} extensions, "
          f"{len(search)} search entries, spec pages for {len(ext_page)} extensions / {len(csr_page)} CSRs in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
