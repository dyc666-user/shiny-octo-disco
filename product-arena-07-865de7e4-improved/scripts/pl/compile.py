"""Engine selection, bounded compilation, fresh artifacts and PDF previews."""
from __future__ import annotations

import functools
import os
import re
import shutil
import subprocess
import time
from typing import Any, Dict, List, Optional

ENGINES = ("latexmk", "xelatex", "lualatex", "pdflatex", "tectonic")


def find_engines() -> List[Dict[str, str]]:
    found: List[Dict[str, str]] = []
    explicit = os.environ.get("PAPER_TEX_ENGINE", "").strip().lower()
    tectonic_bin = os.environ.get("TECTONIC_BIN", "").strip()
    order = [explicit] if explicit in ENGINES else []
    order += [e for e in ENGINES if e not in order]
    for name in order:
        path = ""
        if name == "tectonic" and tectonic_bin and os.path.isfile(tectonic_bin):
            path = tectonic_bin
        if not path:
            path = shutil.which(name) or ""
        if path:
            found.append({"name": name, "path": path})
    return found


def engine_summary(engines: List[Dict[str, str]]) -> str:
    if not engines:
        return "no TeX engine found (latexmk/xelatex/lualatex/pdflatex/tectonic)"
    return ", ".join(f"{e['name']}={e['path']}" for e in engines)


@functools.lru_cache(maxsize=16)
def engine_version(name: str, path: str) -> str:
    if name not in ENGINES:
        return ""
    try:
        p = subprocess.run([path, "--version"], capture_output=True, timeout=10)
        text = p.stdout.decode("utf-8", "replace") or p.stderr.decode("utf-8", "replace")
        return text.splitlines()[0].strip()[:300] if text else ""
    except Exception:
        return ""


def _run(cmd: List[str], cwd: str, timeout: int, env: Dict[str, str],
         deadline: Optional[float] = None) -> Dict[str, Any]:
    started = time.time()
    allowance = timeout
    if deadline is not None:
        allowance = max(0, min(allowance, int(deadline - time.monotonic())))
    if allowance <= 0:
        return {"cmd": cmd, "returncode": 124, "stdout": "", "stderr": "global build deadline exceeded",
                "seconds": 0, "timeout": True}
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=allowance, env=env)
        return {"cmd": cmd, "returncode": p.returncode,
                "stdout": p.stdout.decode("utf-8", "replace"),
                "stderr": p.stderr.decode("utf-8", "replace"),
                "seconds": round(time.time() - started, 1), "timeout": False}
    except subprocess.TimeoutExpired as exc:
        def dec(value: Any) -> str:
            if isinstance(value, bytes):
                return value.decode("utf-8", "replace")
            return str(value or "")
        return {"cmd": cmd, "returncode": 124, "stdout": dec(exc.stdout), "stderr": dec(exc.stderr),
                "seconds": round(time.time() - started, 1), "timeout": True}
    except OSError as exc:
        return {"cmd": cmd, "returncode": 127, "stdout": "", "stderr": str(exc),
                "seconds": round(time.time() - started, 1), "timeout": False}


def _read(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as fh:
            return fh.read().lstrip("\ufeff")
    except OSError:
        return ""


def _active_syntax(text: str) -> str:
    text = re.sub(r"(?<!\\)%[^\n]*", "", text)
    text = re.sub(r"\\iffalse\b.*?\\fi\b", "", text, flags=re.S)
    return re.sub(
        r"\\begin\s*\{(verbatim\*?|lstlisting|minted|Verbatim)\}.*?\\end\s*\{\1\}",
        "", text, flags=re.S,
    )


def _project_text(project_dir: str, main_rel: str = "main.tex") -> str:
    """Read only the reachable main graph and explicitly referenced local macros."""
    chunks = []
    queue = [main_rel]
    seen = set()
    while queue:
        rel = os.path.normpath(queue.pop(0))
        key = rel.replace("\\", "/")
        if key in seen:
            continue
        seen.add(key)
        path = os.path.join(project_dir, rel)
        try:
            if os.path.commonpath([os.path.abspath(path), os.path.abspath(project_dir)]) != os.path.abspath(project_dir):
                continue
        except ValueError:
            continue
        text = _active_syntax(_read(path))
        chunks.append(text)
        for match in re.finditer(r"\\(?:input|include|subfile)\s*(?:\{([^}]+)\}|([^\s%{}]+))", text):
            arg = (match.group(1) or match.group(2) or "").strip()
            for candidate in (arg, arg + ".tex"):
                child = os.path.normpath(os.path.join(os.path.dirname(rel), candidate))
                if os.path.isfile(os.path.join(project_dir, child)):
                    queue.append(child)
                    break
    active = "\n".join(chunks)
    names = set(re.findall(r"\\documentclass\s*(?:\[[^]]*\])?\s*\{([^}]+)\}", active))
    for group in re.findall(r"\\(?:usepackage|RequirePackage)\s*(?:\[[^]]*\])?\s*\{([^}]+)\}", active):
        names.update(item.strip() for item in group.split(",") if item.strip())
    name_stems = {os.path.basename(str(name).replace("\\", "/")) for name in names}
    for base, dirs, files in os.walk(project_dir):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__pycache__"]
        for name in files:
            stem, ext = os.path.splitext(name)
            if stem in name_stems and ext.lower() in {".cls", ".sty", ".ltx"}:
                chunks.append(_active_syntax(_read(os.path.join(base, name))))
    return "\n".join(chunks)


def _syntax(project_dir: str, main_rel: str = "main.tex") -> tuple[bool, bool]:
    text = _project_text(project_dir, main_rel)
    lua = bool(re.search(r"\\(?:directlua|luaescapestring)\b|\\(?:usepackage|RequirePackage)\s*(?:\[[^]]*\])?\s*\{[^}]*\bluacode\b", text))
    cjk = bool(re.search(
        r"\\documentclass\s*(?:\[[^]]*\])?\s*\{[^}]*\bctex(?:art|rep|book|beamer)?\b|"
        r"\\(?:usepackage|RequirePackage)\s*(?:\[[^]]*\])?\s*\{[^}]*\b(?:fontspec|ctex|xeCJK)\b",
        text, re.I))
    return lua, cjk


def _latexmk_mode(engine: Dict[str, str], mode: str) -> Dict[str, str]:
    selected = dict(engine)
    selected["mode"] = mode
    return selected


def select_engine(project_dir: str, main_rel: str,
                  engines: List[Dict[str, str]]) -> Optional[Dict[str, str]]:
    """Select a viable engine without silently violating explicit or syntax requirements."""
    if not engines:
        return None
    explicit = os.environ.get("PAPER_TEX_ENGINE", "").strip().lower()
    by_name = {e["name"]: e for e in engines}
    if explicit in ENGINES and explicit != "latexmk":
        return by_name.get(explicit)
    if explicit == "latexmk":
        wrapper = by_name.get("latexmk")
        if not wrapper:
            return None
        lua, cjk = _syntax(project_dir, main_rel)
        preferred = (("lualatex",) if lua else
                     ("xelatex", "lualatex") if cjk else
                     ("pdflatex", "xelatex", "lualatex"))
        for backend in preferred:
            if backend in by_name:
                return _latexmk_mode(wrapper, backend)
        return None
    lua, cjk = _syntax(project_dir, main_rel)
    if lua:
        if "latexmk" in by_name and "lualatex" in by_name:
            return _latexmk_mode(by_name["latexmk"], "lualatex")
        return by_name.get("lualatex")
    if cjk:
        if "latexmk" in by_name and "xelatex" in by_name:
            return _latexmk_mode(by_name["latexmk"], "xelatex")
        if "xelatex" in by_name:
            return by_name["xelatex"]
        if "tectonic" in by_name:
            return by_name["tectonic"]
        if "latexmk" in by_name and "lualatex" in by_name:
            return _latexmk_mode(by_name["latexmk"], "lualatex")
        return by_name.get("lualatex")
    if "latexmk" in by_name:
        for backend in ("pdflatex", "xelatex", "lualatex"):
            if backend in by_name:
                return _latexmk_mode(by_name["latexmk"], backend)
    # Never let a bare latexmk silently force an undiscovered pdfLaTeX backend.
    for name in ("pdflatex", "xelatex", "lualatex", "tectonic"):
        if name in by_name:
            return by_name[name]
    return engines[0] if engines[0].get("name") != "latexmk" else None


def engine_command(project_dir: str, main_rel: str, engine: Dict[str, str]) -> List[str]:
    cwd = os.path.join(project_dir, os.path.dirname(main_rel)) if os.path.dirname(main_rel) else project_dir
    main_name = os.path.basename(main_rel)
    if engine["name"] == "tectonic":
        return [engine["path"], "-X", "compile", main_name, "--keep-logs", "--keep-intermediates"]
    if engine["name"] == "latexmk":
        lua, cjk = _syntax(project_dir, main_rel)
        mode = engine.get("mode") or ("lualatex" if lua else ("xelatex" if cjk else "pdflatex"))
        flag = {"lualatex": "-pdflua", "xelatex": "-pdfxe", "pdflatex": "-pdf"}[mode]
        return [engine["path"], flag, "-interaction=nonstopmode", "-halt-on-error",
                "-file-line-error", "-g", main_name]
    return [engine["path"], "-interaction=nonstopmode", "-halt-on-error",
            "-file-line-error", main_name]


def _remove_stale(path: str) -> None:
    # Fail closed: an undeletable old artifact must never be presented as fresh.
    if os.path.isfile(path):
        os.remove(path)


def build_once(project_dir: str, main_rel: str, engine: Dict[str, str],
               cache_dir: str, timeout: int = 120,
               deadline: Optional[float] = None) -> Dict[str, Any]:
    cwd = os.path.join(project_dir, os.path.dirname(main_rel)) if os.path.dirname(main_rel) else project_dir
    main_name = os.path.basename(main_rel)
    stem = os.path.splitext(main_name)[0]
    pdf_path = os.path.join(cwd, stem + ".pdf")
    log_path = os.path.join(cwd, stem + ".log")
    cmd = engine_command(project_dir, main_rel, engine)
    try:
        _remove_stale(pdf_path)
        _remove_stale(log_path)
    except OSError as exc:
        failed = {"cmd": cmd, "returncode": 125, "stdout": "",
                  "stderr": "cannot remove stale build artifact: " + str(exc),
                  "seconds": 0, "timeout": False}
        return {"ok": False, "returncode": 125, "engine": engine,
                "engine_version": engine_version(engine["name"], engine["path"]),
                "cmd": cmd, "stdout": "", "stderr": failed["stderr"], "seconds": 0,
                "timeout": False, "pdf_path": "", "log_path": "", "log_text": "", "runs": [failed]}
    env = dict(os.environ)
    env.setdefault("TEXMFVAR", os.path.join(cache_dir, "texmfvar"))
    env.setdefault("TEXMFCACHE", os.path.join(cache_dir, "texmfcache"))
    if engine["name"] == "tectonic":
        env.setdefault("TECTONIC_CACHE_DIR", os.path.join(cache_dir, "tectonic"))
    runs = [_run(cmd, cwd, timeout, env, deadline)]
    first = runs[0]

    # A failed or timed-out first pass must not trigger bibliography/rerun cascades.
    if (engine["name"] in ("xelatex", "lualatex", "pdflatex")
            and first["returncode"] == 0 and not first["timeout"]):
        aux = os.path.join(cwd, stem + ".aux")
        log = _read(log_path)
        bib_ran = False
        if os.path.isfile(aux):
            aux_text = _read(aux)
            source_text = _project_text(project_dir, main_rel)
            backend_match = re.search(r"\\(?:usepackage|RequirePackage)\s*\[([^]]*)\]\s*\{biblatex\}", source_text, re.I)
            backend = ""
            if backend_match:
                selected = re.search(r"backend\s*=\s*(bibtex|biber)", backend_match.group(1), re.I)
                backend = selected.group(1).lower() if selected else ""
            biblatex = bool(re.search(r"\\abx@aux@cite|biblatex", aux_text + "\n" + log + "\n" + source_text, re.I))
            main_bbl = os.path.join(cwd, stem + ".bbl")
            has_bib_database = any(
                name.lower().endswith(".bib")
                for base, dirs, files in os.walk(project_dir)
                for name in files
            )
            needs_biber = backend != "bibtex" and (
                (biblatex and os.path.isfile(os.path.join(cwd, stem + ".bcf")))
                or (biblatex and (has_bib_database or not os.path.isfile(main_bbl)))
                or bool(re.search(r"biblatex.*(?:please.*)?\(?(?:re\)?run|rerun).*biber", log, re.I))
            )
            needs_bibtex = not needs_biber and bool(re.search(r"\\bibdata", aux_text)) and (
                has_bib_database or not os.path.isfile(main_bbl) or backend == "bibtex"
            )
            if needs_biber:
                biber = shutil.which("biber")
                if biber:
                    runs.append(_run([biber, stem], cwd, timeout, env, deadline))
                else:
                    runs.append({"cmd": ["biber", stem], "returncode": 127, "stdout": "",
                                 "stderr": "biber is required by biblatex but unavailable", "seconds": 0, "timeout": False})
                bib_ran = True
            elif needs_bibtex:
                bibtex = shutil.which("bibtex")
                if bibtex:
                    runs.append(_run([bibtex, stem], cwd, timeout, env, deadline))
                else:
                    runs.append({"cmd": ["bibtex", stem], "returncode": 127, "stdout": "",
                                 "stderr": "bibtex is required by the bibliography database but unavailable", "seconds": 0, "timeout": False})
                bib_ran = True
        if not runs[-1]["timeout"] and runs[-1]["returncode"] == 0:
            for pass_no in range(2):
                log = _read(log_path)
                needs = bib_ran or pass_no > 0 and bool(re.search(
                    r"Rerun|undefined references|Citation .* undefined", log, re.I))
                if pass_no == 0 and not bib_ran:
                    needs = bool(re.search(r"Rerun|undefined references|Citation .* undefined", log, re.I))
                if not needs:
                    break
                runs.append(_run(cmd, cwd, timeout, env, deadline))
                if runs[-1]["timeout"] or runs[-1]["returncode"] != 0:
                    break
                bib_ran = False

    fresh_pdf = os.path.isfile(pdf_path) and os.path.getsize(pdf_path) > 800
    fresh_log = os.path.isfile(log_path)
    ok = runs[-1]["returncode"] == 0 and fresh_pdf
    stderr = "\n".join(r["stderr"] for r in runs if r["stderr"].strip())
    stdout = "\n".join(r["stdout"] for r in runs if r["stdout"].strip())
    return {
        "ok": ok, "returncode": runs[-1]["returncode"], "engine": engine,
        "engine_version": engine_version(engine["name"], engine["path"]),
        "cmd": cmd, "stdout": stdout[-12000:], "stderr": stderr[-12000:],
        "seconds": round(sum(r["seconds"] for r in runs), 1),
        "timeout": any(r["timeout"] for r in runs),
        "pdf_path": pdf_path if fresh_pdf else "",
        "log_path": log_path if fresh_log else "",
        "log_text": _read(log_path) if fresh_log else "",
        "runs": runs,
    }


def pdf_pages(path: str) -> int:
    exe = shutil.which("pdfinfo")
    if exe:
        try:
            p = subprocess.run([exe, path], capture_output=True, timeout=30)
            m = re.search(r"Pages:\s*(\d+)", p.stdout.decode("utf-8", "replace"))
            if m:
                return int(m.group(1))
        except Exception:
            pass
    try:
        import pypdf  # type: ignore
        return len(pypdf.PdfReader(path).pages)
    except Exception:
        pass
    try:
        import zlib
        with open(path, "rb") as fh:
            data = fh.read()
        pages = len(re.findall(rb"/Type\s*/Page(?![s])", data))
        if pages:
            return pages
        for raw in re.findall(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
            try:
                dec = zlib.decompress(raw)
            except Exception:
                continue
            pages += len(re.findall(rb"/Type\s*/Page(?![s])", dec))
        if pages:
            return pages
        m = re.search(rb"/Count\s+(\d+)", data)
        if m:
            return int(m.group(1))
    except OSError:
        pass
    return 0


def render_preview(pdf: str, out_dir: str, dpi: int = 110,
                   deadline: Optional[float] = None) -> List[str]:
    exe = shutil.which("pdftoppm")
    if not exe or not os.path.isfile(pdf):
        return []
    os.makedirs(out_dir, exist_ok=True)
    prefix = os.path.join(out_dir, "page")
    try:
        if deadline is not None and deadline <= time.monotonic():
            return []
        timeout = 60 if deadline is None else max(1, min(60, int(deadline - time.monotonic())))
        p = subprocess.run([exe, "-png", "-r", str(dpi), "-f", "1", "-l", "2", pdf, prefix],
                           capture_output=True, timeout=timeout)
        if p.returncode != 0:
            return []
    except Exception:
        return []
    return [os.path.join(out_dir, name) for name in sorted(os.listdir(out_dir))
            if name.startswith("page") and name.endswith(".png")]
