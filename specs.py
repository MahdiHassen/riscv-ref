#!/usr/bin/env python3
"""RISC-V non-ISA specifications (RISC-V International GitHub releases) for riscv-ref.

Downloads the latest release PDF(s) of each spec into $RISCVREF_PDF_DIR (default ./pdfs; older releases of the
same document are removed), and writes pdf/specs.json for build.py's manuals page.
    python3 specs.py
"""
import json, os, re, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.abspath(os.environ.get("RISCVREF_PDF_DIR") or os.path.join(ROOT, "pdfs"))
SPECS = [  # (repo, label, group)
    ("riscv/riscv-aia", "Advanced Interrupt Architecture (AIA)", "Interrupts & memory system"),
    ("riscv/riscv-plic-spec", "Platform-Level Interrupt Controller (PLIC)", "Interrupts & memory system"),
    ("riscv/riscv-fast-interrupt", "Fast interrupts (CLIC)", "Interrupts & memory system"),
    ("riscv-non-isa/riscv-iommu", "IOMMU", "Interrupts & memory system"),
    ("riscv/riscv-debug-spec", "Debug", "Debug & trace"),
    ("riscv-non-isa/riscv-trace-spec", "Efficient Trace (E-Trace)", "Debug & trace"),
    ("riscv-non-isa/e-trace-encap", "E-Trace encapsulation", "Debug & trace"),
    ("riscv-non-isa/tg-nexus-trace", "N-Trace", "Debug & trace"),
    ("riscv-non-isa/riscv-sbi-doc", "Supervisor Binary Interface (SBI)", "Software interfaces"),
    ("riscv-non-isa/riscv-elf-psabi-doc", "ELF psABI", "Software interfaces"),
    ("riscv-non-isa/riscv-semihosting", "Semihosting", "Software interfaces"),
    ("riscv-non-isa/riscv-asm-manual", "Assembly programmer's manual", "Software interfaces"),
    ("riscv-non-isa/riscv-c-api-doc", "C API", "Software interfaces"),
    ("riscv/riscv-profiles", "Profiles (RVA/RVB)", "Platforms"),
    ("riscv-non-isa/riscv-brs", "Boot and Runtime Services (BRS)", "Platforms"),
    ("riscv-non-isa/riscv-server-platform", "Server Platform", "Platforms"),
    ("riscv-non-isa/riscv-ras-eri", "RAS Error-record Register Interface (RERI)", "RAS & QoS"),
    ("riscv-non-isa/riscv-cbqri", "Capacity and Bandwidth QoS (CBQRI)", "RAS & QoS"),
]


def safe(s):
    return re.sub(r'[\\/:*?"<>|]+', "-", s).strip()


def get(url):
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "riscv-ref"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def main():
    os.makedirs(LIB, exist_ok=True)
    os.makedirs(os.path.join(ROOT, "pdf"), exist_ok=True)
    out_path = os.path.join(ROOT, "pdf", "specs.json")
    prev = {(d["repo"], d["asset"]): d for d in (json.load(open(out_path)) if os.path.exists(out_path) else [])}
    docs, new = [], 0
    for repo, label, group in SPECS:
        try:
            rel = get(f"https://api.github.com/repos/{repo}/releases/latest")
        except Exception as e:
            print(f"{repo}: release lookup failed ({e}); keeping what we have")
            docs += [d for (r, _), d in prev.items() if r == repo]
            continue
        tag = rel.get("tag_name", "")
        draft = bool(re.match(r"v?0\.", tag))
        for a in rel.get("assets", []):
            if not a["name"].lower().endswith(".pdf"):
                continue
            stem = a["name"][:-4]
            fname = safe(f"{label} - {stem} ({tag}).pdf")
            dest = os.path.join(LIB, fname)
            if not os.path.exists(dest):
                try:
                    urllib.request.urlretrieve(a["browser_download_url"], dest + ".part")
                    with open(dest + ".part", "rb") as f:
                        if f.read(5) != b"%PDF-":
                            raise ValueError("not a PDF")
                    os.replace(dest + ".part", dest)
                    print(f"{repo}: downloaded {fname}")
                    new += 1
                except Exception as e:
                    print(f"{repo}: {a['name']} failed ({e})")
                    if os.path.exists(dest + ".part"):
                        os.remove(dest + ".part")
                    old = prev.get((repo, a["name"]))
                    if old:
                        docs.append(old)
                    continue
                prefix = safe(f"{label} - {stem} (")
                for f in os.listdir(LIB):          # older releases of this document
                    if f.startswith(prefix) and f != fname:
                        os.remove(os.path.join(LIB, f))
                        print(f"{repo}: removed old {f}")
            docs.append({"repo": repo, "asset": a["name"], "label": label, "group": group, "tag": tag,
                         "date": (rel.get("published_at") or "")[:10], "draft": draft, "file": fname,
                         "size": os.path.getsize(dest)})
    json.dump(docs, open(out_path, "w"), indent=1)
    print(f"specs: {len(docs)} PDFs ({new} new)")


if __name__ == "__main__":
    main()
