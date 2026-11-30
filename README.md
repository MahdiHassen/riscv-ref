# riscv-ref

Build your own **offline RISC-V reference**: a static website with every instruction, CSR and extension, all
marked **ratified / frozen / development / unratified**. It also has an instruction decoder, instant search and the
official spec PDFs.

It runs on your own machine and makes no network requests while browsing. Light and dark themes follow your system.

## Quick start

```bash
git clone <this repo> riscv-ref && cd riscv-ref
./update.sh                 # clone the data, fetch the spec PDFs, build site/
cd site && python3 -m http.server 8000      # then open http://localhost:8000
```

Needs `git`, `curl`, `python3` and PyYAML (`pip install pyyaml` or `apt install python3-yaml`). Optional:
`poppler-utils` (`pdftotext`) to link extension and CSR pages to their section in the ISA manual. A build takes about
4 s; the first run downloads ~200 MB.

## What you get

- **Instructions** (`insn/<name>.html`), about 2,000 in all:
  - About 1,400 from the RISC-V Unified Database. Each has its long name, defining extensions, assembly syntax,
    encoding diagrams (16-bit compressed and 32-bit, RV32/RV64 variants), description, privilege-mode access, IDL
    operation, pseudoinstructions and hints.
  - About 600 more from riscv-opcodes, mostly unratified proposals. These have their encodings only.
- **CSRs** (`csr/<name>.html`): address, privilege mode, length, field diagrams for RV32/RV64, and each field's type,
  reset value and description.
- **Extensions** (`ext/<name>.html`): status, versions, ratification dates, requirements, instructions and CSRs.
- **Decoder** (`decode.html`): 16- and 32-bit hex words.
- **Search** on every page: press `/`.
- **Manuals** (`manuals.html`): the ISA manual plus the non-ISA specs (AIA, PLIC, CLIC, IOMMU, Debug, E-Trace,
  N-Trace, SBI, ELF psABI, semihosting, assembly manual, C API, RVA/RVB profiles, BRS, Server Platform, RERI, CBQRI).
  These are the latest GitHub releases, grouped by topic, with 0.x releases marked as drafts.

## Sources and licences

| Source | Licence |
|---|---|
| [RISC-V Unified Database](https://github.com/riscv/riscv-unified-db) | BSD-3-Clause-Clear |
| [riscv-opcodes](https://github.com/riscv/riscv-opcodes) | BSD-3-Clause |
| [RISC-V ISA manual](https://github.com/riscv/riscv-isa-manual) and the other RISC-V International specs | CC-BY-4.0 |

All of these are openly licensed, so a built site can be shared, with attribution (the footer credits the sources).

## Files

| Path | What |
|---|---|
| `update.sh` | Pull the data and PDFs, rebuild only when something changed (`--force` to always rebuild) |
| `build.py` | YAML + opcodes → `site/` (built in `site.tmp/`, then swapped in) |
| `specs.py` | Downloads the non-ISA spec PDFs → `pdf/specs.json` |
| `assets.py` | Stylesheet and search script |
| `udb/`, `opcodes/`, `pdf/`, `pdfs/`, `site/` | Downloaded or generated (git-ignored) |

## Settings

Set these in the environment or in a `local.env` file next to `update.sh` (git-ignored):

| Variable | Default | |
|---|---|---|
| `RISCVREF_PDF_DIR` | `./pdfs` | where the spec PDFs are kept (`site/pdf` links to it) |
| `RISCVREF_FETCH_PDFS` | `1` | `0` = don't download PDFs |
| `POPPLER_IMAGE` | | docker image with `pdftotext`, used if poppler isn't installed |
| `MANUALS_NOTE` | | an extra sentence for the manuals page |

## Keeping it current

The Unified Database changes almost daily. Run `./update.sh` daily (cron or a systemd timer). It only rebuilds when
something changed and logs to `update.log`. New releases of the spec PDFs replace the old ones.

## Serving

`site/` is plain static files. Any web server works; the PDFs are reached through the `site/pdf` symlink, so let the
server follow symlinks or map `/pdf/` to `RISCVREF_PDF_DIR`.

## Licence

The scripts are MIT-licensed (see `LICENSE`). The data keeps its own licences, listed above.
