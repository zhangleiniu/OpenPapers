# utils.py
"""Robust utilities with error handling."""

import os
import requests
import time
import json
import re
import random
import threading
from pathlib import Path
from typing import List, Dict, Optional
import logging
import unicodedata
from collections import defaultdict

from config import DEFAULT_REQUEST_DELAY, DEFAULT_RETRY_ATTEMPTS, DEFAULT_TIMEOUT, USER_AGENT

logger = logging.getLogger(__name__)


# conference -> (entry_type, venue_field, venue_value, organization_or_None)
VENUE = {
    "aaai":    ("inproceedings", "booktitle", "Proceedings of the AAAI Conference on Artificial Intelligence", None),
    "acl":     ("inproceedings", "booktitle", "Proceedings of the Annual Meeting of the Association for Computational Linguistics", None),
    "emnlp":   ("inproceedings", "booktitle", "Proceedings of the Conference on Empirical Methods in Natural Language Processing", None),
    "naacl":   ("inproceedings", "booktitle", "Proceedings of the Conference of the North American Chapter of the Association for Computational Linguistics", None),
    "cvpr":    ("inproceedings", "booktitle", "Proceedings of the IEEE/CVF Conference on Computer Vision and Pattern Recognition", None),
    "cvprfindings": ("inproceedings", "booktitle", "Findings of the IEEE/CVF Conference on Computer Vision and Pattern Recognition", None),
    "iccv":    ("inproceedings", "booktitle", "Proceedings of the IEEE/CVF International Conference on Computer Vision", None),
    "eccv":    ("inproceedings", "booktitle", "European Conference on Computer Vision", "Springer"),
    "iclr":    ("inproceedings", "booktitle", "International Conference on Learning Representations", None),
    "icml":    ("inproceedings", "booktitle", "International Conference on Machine Learning", "PMLR"),
    "aistats": ("inproceedings", "booktitle", "International Conference on Artificial Intelligence and Statistics", "PMLR"),
    "colt":    ("inproceedings", "booktitle", "Conference on Learning Theory", "PMLR"),
    "uai":     ("inproceedings", "booktitle", "Conference on Uncertainty in Artificial Intelligence", "PMLR"),
    "ijcai":   ("inproceedings", "booktitle", "International Joint Conference on Artificial Intelligence", None),
    "neurips": ("inproceedings", "booktitle", "Advances in Neural Information Processing Systems", None),
    "jmlr":    ("article", "journal", "Journal of Machine Learning Research", None),
    "aclfindings": ("inproceedings", "booktitle", "Findings of the Association for Computational Linguistics", None),
    "tacl":    ("article", "journal", "Transactions of the Association for Computational Linguistics", None),
    "tmlr":    ("article", "journal", "Transactions on Machine Learning Research", None),
    "eacl":    ("inproceedings", "booktitle", "Proceedings of the Conference of the European Chapter of the Association for Computational Linguistics", None),
    "coling":  ("inproceedings", "booktitle", "Proceedings of the International Conference on Computational Linguistics", None),
    "colm":    ("inproceedings", "booktitle", "Conference on Language Modeling", None),
    "corl":    ("inproceedings", "booktitle", "Conference on Robot Learning", "PMLR"),
    "aamas":   ("inproceedings", "booktitle", "Proceedings of the International Conference on Autonomous Agents and Multiagent Systems", "International Foundation for Autonomous Agents and Multiagent Systems"),
    "ecai":    ("inproceedings", "booktitle", "European Conference on Artificial Intelligence", "IOS Press"),
}

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "on", "in", "of", "to",
    "for", "and", "or", "how", "why", "what", "when", "where", "with", "without",
    "from", "by", "at", "as", "into", "via", "do", "does",
}

PARTICLES = {
    "van", "von", "de", "del", "della", "der", "di", "da", "dos", "du",
    "la", "le", "el", "den", "ten", "ter", "vande",
}

ACCENTS = {
    "ä": '{\\"a}', "ö": '{\\"o}', "ü": '{\\"u}', "ë": '{\\"e}', "ï": '{\\"i}', "ÿ": '{\\"y}',
    "Ä": '{\\"A}', "Ö": '{\\"O}', "Ü": '{\\"U}',
    "á": "{\\'a}", "é": "{\\'e}", "í": "{\\'i}", "ó": "{\\'o}", "ú": "{\\'u}", "ý": "{\\'y}",
    "Á": "{\\'A}", "É": "{\\'E}", "ç": "{\\c c}", "Ç": "{\\c C}",
    "à": "{\\`a}", "è": "{\\`e}", "ì": "{\\`i}", "ò": "{\\`o}", "ù": "{\\`u}",
    "â": "{\\^a}", "ê": "{\\^e}", "î": "{\\^i}", "ô": "{\\^o}", "û": "{\\^u}",
    "ñ": "{\\~n}", "ã": "{\\~a}", "õ": "{\\~o}",
    "ß": "{\\ss}", "ø": "{\\o}", "Ø": "{\\O}", "å": "{\\aa}", "Å": "{\\AA}",
    "ł": "{\\l}", "Ł": "{\\L}", "č": "{\\v c}", "š": "{\\v s}", "ž": "{\\v z}",
    "ś": "{\\'s}", "ń": "{\\'n}", "ć": "{\\'c}", "ą": "{\\k a}", "ę": "{\\k e}",
}

SPECIAL = {
    "&": "\\&", "%": "\\%", "$": "\\$", "#": "\\#", "_": "\\_",
    "{": "\\{", "}": "\\}",
    "~": "\\textasciitilde{}", "^": "\\textasciicircum{}", "\\": "\\textbackslash{}",
}

# Readers accept a %%EOF marker anywhere in the last 1024 bytes (Adobe's
# implementation note); a file without one there was truncated, even when an
# earlier incremental-update section still carries its own %%EOF.
PDF_EOF_WINDOW = 1024


def pdf_file_problem(path: Path, min_size: int = 0) -> Optional[str]:
    """Return why ``path`` is not a complete PDF, or None if it looks valid.

    Problems are ``"undersized"`` (smaller than ``min_size``),
    ``"invalid_signature"`` (no leading ``%PDF-``) and ``"missing_eof"``
    (no ``%%EOF`` in the trailing window, i.e. a truncated file). Raises
    OSError if the file cannot be read.
    """
    size = path.stat().st_size
    if size < min_size:
        return "undersized"
    with path.open("rb") as handle:
        if handle.read(5) != b"%PDF-":
            return "invalid_signature"
        handle.seek(max(0, size - PDF_EOF_WINDOW))
        if b"%%EOF" not in handle.read():
            return "missing_eof"
    return None


def required_field_missing(paper: Dict, field: str) -> bool:
    """Return whether ``paper`` lacks a required completeness ``field``.

    ACL Anthology erratum records (title ``Erratum: ...``) are archival
    papers that legitimately have no abstract, so ``abstract`` is optional
    for them.
    """
    if paper.get(field):
        return False
    if field == "abstract":
        title = str(paper.get("title", "")).lstrip().lower()
        return not title.startswith("erratum:")
    return True


def create_gemini_model(system_prompt: str):
    """Initialize Vertex AI and return a GenerativeModel, or None if not configured.

    Reads GCP_PROJECT_ID, GCP_LOCATION, and GEMINI_MODEL from the environment.
    Safe to call multiple times — vertexai.init() is idempotent.
    """
    try:
        import vertexai
        from vertexai.generative_models import GenerativeModel
    except ImportError:
        logger.error("vertexai package not installed.")
        return None

    project_id = os.getenv("GCP_PROJECT_ID")
    if not project_id:
        logger.warning("GCP_PROJECT_ID not set — LLM features disabled.")
        return None

    location   = os.getenv("GCP_LOCATION", "us-central1")
    model_name = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")

    try:
        vertexai.init(project=project_id, location=location)
        model = GenerativeModel(model_name=model_name, system_instruction=system_prompt)
        logger.info(f"Vertex AI initialized with model {model_name}")
        return model
    except Exception as e:
        logger.error(f"Failed to initialize Vertex AI: {e}")
        return None


def llm_json_config():
    """Return a GenerationConfig for strict JSON output at low temperature.

    Returned as a function (not a module-level constant) to avoid importing
    vertexai at module load time for scrapers that don't need it.
    """
    from vertexai.generative_models import GenerationConfig
    return GenerationConfig(response_mime_type="application/json", temperature=0.1)


class RobustSession:
    """HTTP session with robust error handling and rate limiting."""
    
    def __init__(self, delay: float = DEFAULT_REQUEST_DELAY, 
                 retry_attempts: int = DEFAULT_RETRY_ATTEMPTS,
                 timeout: int = DEFAULT_TIMEOUT):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': USER_AGENT,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,application/pdf,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
        })
        self.delay = delay
        self.retry_attempts = retry_attempts
        self.timeout = timeout
        self.last_request = 0
        self.rate_limited_until = 0
        self._rate_lock = threading.Lock()
    
    def get(self, url: str, **kwargs) -> Optional[requests.Response]:
        """Make GET request with retry and rate-limit handling."""
        return self._request("GET", url, **kwargs)

    def post(self, url: str, **kwargs) -> Optional[requests.Response]:
        """Make POST request with retry and rate-limit handling."""
        return self._request("POST", url, **kwargs)

    def _request(self, method: str, url: str, **kwargs) -> Optional[requests.Response]:
        """Internal: execute an HTTP request with retries and rate limiting."""
        quiet_404 = kwargs.pop("quiet_404", False)
        for attempt in range(self.retry_attempts + 1):
            try:
                # Serialize request starts so concurrent transfers still obey
                # the configured aggregate request rate.
                with self._rate_lock:
                    if time.time() < self.rate_limited_until:
                        wait_time = self.rate_limited_until - time.time()
                        logger.warning(f"Rate limited, waiting {wait_time:.1f}s")
                        time.sleep(wait_time)

                    elapsed = time.time() - self.last_request
                    if elapsed < self.delay:
                        sleep_time = self.delay - elapsed + random.uniform(0, 0.1)
                        time.sleep(sleep_time)

                    self.last_request = time.time()

                timeout = kwargs.pop('timeout', self.timeout)
                response = self.session.request(method, url, timeout=timeout, **kwargs)

                if response.status_code == 200:
                    return response
                elif response.status_code == 429:
                    retry_after = response.headers.get('Retry-After', 60)
                    self._handle_rate_limit(int(retry_after))
                    continue
                elif response.status_code in [500, 502, 503, 504]:
                    logger.warning(f"Server error {response.status_code} for {url}, attempt {attempt + 1}")
                    time.sleep(2 ** attempt)
                    continue
                elif response.status_code == 404:
                    if not quiet_404:
                        logger.warning(f"Not found: {url}")
                    return None
                elif response.status_code == 403:
                    logger.error(f"Access forbidden: {url}")
                    return None
                else:
                    response.raise_for_status()

            except requests.exceptions.Timeout:
                logger.warning(f"Timeout for {url}, attempt {attempt + 1}")
                time.sleep(2 ** attempt)

            except requests.exceptions.ConnectionError:
                logger.warning(f"Connection error for {url}, attempt {attempt + 1}")
                time.sleep(2 ** attempt)

            except requests.exceptions.RequestException as e:
                logger.error(f"Request failed for {url}: {e}")
                if attempt == self.retry_attempts:
                    return None
                time.sleep(2 ** attempt)

        logger.error(f"All retry attempts failed for {url}")
        return None
    
    def _handle_rate_limit(self, retry_after: int):
        """Handle rate limiting."""
        # Set rate limit timeout
        self.rate_limited_until = time.time() + retry_after
        logger.warning(f"Rate limited for {retry_after}s")
    
    def download_file(self, url: str, filepath: Path, overwrite: bool = False,
                      method: str = "GET", **request_kwargs) -> bool:
        """Download file with error handling.

        A valid existing PDF is kept unless ``overwrite`` is set. The new
        file is written beside the target and only replaces it once the
        download completes and passes ``pdf_file_problem``, so a failed or
        invalid (e.g. truncated) download never replaces the old file.
        ``method`` allows sources that serve PDFs from a form POST.
        """
        partial = filepath.with_name(filepath.name + ".part")
        try:
            # Skip if file already exists
            if filepath.exists() and not overwrite:
                try:
                    problem = pdf_file_problem(filepath, min_size=1024)
                except OSError as exc:
                    problem = f"unreadable ({exc})"
                if problem is None:
                    logger.debug(f"File already exists: {filepath.name}")
                    return True
                logger.warning("Replacing invalid existing PDF (%s): %s",
                               problem, filepath)
            
            if method == "GET":
                response = self.get(url, stream=True, **request_kwargs)
            else:
                response = self._request(method, url, stream=True, **request_kwargs)
            if not response:
                return False
            
            # Create directory
            filepath.parent.mkdir(parents=True, exist_ok=True)
            
            # Download with progress for large files
            total_size = int(response.headers.get('content-length', 0))
            downloaded = 0
            
            with open(partial, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)
                        
                        # Log progress for large files
                        if total_size > 1024*1024 and downloaded % (1024*1024) == 0:  # Every MB
                            progress = (downloaded / total_size) * 100
                            logger.debug(f"Download progress: {progress:.1f}%")
            
            problem = pdf_file_problem(partial, min_size=1024)
            if problem is not None:
                logger.warning(
                    "Rejected downloaded PDF from %s (%s, %s bytes); "
                    "kept existing file, if any", url, problem,
                    f"{downloaded:,}")
                partial.unlink(missing_ok=True)
                return False
            partial.replace(filepath)
            logger.debug(f"Downloaded: {filepath.name} ({downloaded:,} bytes)")
            return True
            
        except Exception as e:
            logger.error(f"Download failed for {url}: {e}")
            # Clean up partial file
            if partial.exists():
                try:
                    partial.unlink()
                except:
                    pass
            return False


def _update_pdf_completeness_index(
    metadata_dir: Path, conference: str, year: int, papers: List[Dict]
) -> None:
    """Best-effort update of the dashboard's PDF-completeness sidecar index.

    The dashboard used to answer "are this year's PDFs all downloaded?" by
    re-reading and JSON-parsing every venue's full metadata file on every
    page load — expensive on a large, external-volume corpus. This index is
    updated once, right here, from the ``papers`` list this function
    already has in memory, so the dashboard only ever needs to read one
    small file instead of the whole corpus. Never raises: a failed update
    only means a stale display hint, not a scraper failure.
    """
    index_path = metadata_dir / "pdf_completeness.v1.json"
    complete = bool(papers) and all(
        isinstance(paper, dict) and bool(paper.get("pdf_path"))
        for paper in papers
    )
    try:
        try:
            payload = json.loads(index_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            payload = {}
        completeness = payload.get("completeness") if isinstance(payload, dict) else None
        if not isinstance(completeness, dict):
            completeness = {}
        venue_entry = completeness.get(conference)
        completeness[conference] = {
            **(venue_entry if isinstance(venue_entry, dict) else {}),
            str(year): complete,
        }
        tmp_path = index_path.with_suffix(".json.tmp")
        tmp_path.write_text(
            json.dumps(
                {"schema_version": 1, "completeness": completeness},
                indent=2, sort_keys=True,
            ),
            encoding="utf-8",
        )
        tmp_path.replace(index_path)
    except OSError as e:
        logger.error(f"Failed to update PDF completeness index: {e}")


def save_papers(papers: List[Dict], conference: str, year: int):
    """Save papers to JSON with error handling."""
    try:
        from config import METADATA_DIR

        conf_dir = METADATA_DIR / conference
        conf_dir.mkdir(parents=True, exist_ok=True)

        filepath = conf_dir / f"{conference}_{year}.json"

        # Create backup if file exists
        if filepath.exists():
            backup_path = filepath.with_suffix('.json.bak')
            filepath.rename(backup_path)
            logger.info(f"Created backup: {backup_path}")

        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(papers, f, indent=2, ensure_ascii=False)

        logger.info(f"Saved {len(papers)} papers to {filepath}")
        _update_pdf_completeness_index(METADATA_DIR, conference, year, papers)

    except Exception as e:
        logger.error(f"Failed to save papers: {e}")


def load_papers(conference: str, year: int) -> List[Dict]:
    """Load papers from JSON with error handling."""
    try:
        from config import METADATA_DIR
        
        filepath = METADATA_DIR / conference / f"{conference}_{year}.json"
        
        if filepath.exists():
            with open(filepath, 'r', encoding='utf-8') as f:
                papers = json.load(f)
                logger.info(f"Loaded {len(papers)} existing papers")
                return papers
    
    except Exception as e:
        logger.error(f"Failed to load papers: {e}")
    
    return []


def sanitize_filename(filename: str) -> str:
    """Make filename safe for filesystem."""
    # Remove problematic characters
    filename = re.sub(r'[<>:"/\\|?*]', '_', filename)
    # Limit length
    return filename[:100].strip()


def get_paper_filename(paper: Dict) -> str:
    """Generate a good filename for a paper."""
    paper_id = paper.get('id', 'unknown')
    title = paper.get('title', '')
    
    if title:
        # Create readable filename with title
        safe_title = sanitize_filename(title)[:50]  # Limit title length
        return f"{paper_id}_{safe_title}.pdf"
    else:
        return f"{paper_id}.pdf"
    




def _ascii_fold(s):
    s = (s.replace("ß", "ss").replace("ø", "o").replace("Ø", "O")
           .replace("ł", "l").replace("Ł", "L").replace("đ", "d").replace("Đ", "D"))
    nfkd = unicodedata.normalize("NFKD", s)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def _latex_escape(text):
    out = []
    for ch in text:
        if ch in ACCENTS:
            out.append(ACCENTS[ch])
        elif ch in SPECIAL:
            out.append(SPECIAL[ch])
        else:
            out.append(ch)
    return "".join(out)


def _split_name(fullname):
    """('Nafie El Amrani') -> ('Nafie', 'El Amrani'); mononym -> ('', name)."""
    toks = fullname.split()
    if not toks:
        return "", ""
    if len(toks) == 1:
        return "", toks[0]
    surname = [toks[-1]]
    i = len(toks) - 2
    while i >= 1 and toks[i].lower() in PARTICLES:
        surname.insert(0, toks[i])
        i -= 1
    return " ".join(toks[:i + 1]).strip(), " ".join(surname).strip()


def _first_title_keyword(title):
    for word in title.strip().split():
        wl = _ascii_fold(word).lower()
        m = re.match(r"[a-z0-9]+", wl)
        if not m:
            continue
        token = m.group(0)
        if token in STOPWORDS:
            continue
        return token
    return ""


def _base_cite_key(conf, year, title, authors):
    _, surname = _split_name(authors[0])
    last_token = surname.split()[-1] if surname else ""
    sk = re.sub(r"[^a-z0-9]", "", _ascii_fold(last_token).lower())
    return f"{sk}{year}{_first_title_keyword(title)}"


def _format_authors(authors):
    parts = []
    for a in authors:
        given, surname = _split_name(a)
        if given:
            parts.append(f"{_latex_escape(surname)}, {_latex_escape(given)}")
        else:
            parts.append(_latex_escape(surname))
    return " and ".join(parts)


def _suffix(i):
    s, i = "", i + 1
    while i > 0:
        i, r = divmod(i - 1, 26)
        s = chr(97 + r) + s
    return s


# Bibliographic fields we'll pull from a publisher-supplied BibTeX/citation
# record when a scraper found one, keyed by the order they should appear in.
# "booktitle"/"organization" override the static VENUE table when the source
# has a more precise value (e.g. an edition number or a specific volume).
_EXTRA_FIELD_ORDER = [
    "editor", "volume", "number", "series", "pages", "month",
    "address", "note", "doi", "isbn",
]

_BIBFIELD_RE = re.compile(
    r'(\w+)\s*=\s*(?:\{((?:[^{}]|\{[^{}]*\})*)\}|"([^"]*)")\s*,?')

# Also covers roman-numeral front-matter pages (e.g. ACL Anthology reports
# "xl-lxxv" for some front-matter items, with a plain single hyphen already).
_PAGE_DASH_RE = re.compile(r"(?<=[0-9ivxlcdm])[\-‐‑‒–—―](?=[0-9ivxlcdm])")


def parse_bibtex_fields(raw: str) -> Dict[str, str]:
    """Pull field -> value pairs out of a raw BibTeX entry (brace or quoted
    values, one optional level of nested braces). Not a full BibTeX parser —
    good enough for the well-formed entries publishers hand out."""
    fields = {}
    for match in _BIBFIELD_RE.finditer(raw):
        key = match.group(1).lower()
        value = match.group(2) if match.group(2) is not None else match.group(3)
        value = re.sub(r"\s+", " ", value).strip()
        if key not in fields:
            fields[key] = value
    return fields


def normalize_bibtex_pages(raw: str) -> str:
    """Collapse any dash between two digits (en/em-dash or hyphen) to the
    BibTeX-conventional double hyphen, e.g. "1–21" or "1-21" -> "1--21"."""
    return _PAGE_DASH_RE.sub("--", raw)


def _build_bibtex(conf, year, title, authors, key, extra=None):
    etype, vfield, vvalue, org = VENUE[conf]
    extra = extra or {}
    vvalue = extra.get("booktitle") or vvalue
    org = extra.get("organization") or org

    lines = [f"@{etype}{{{key},",
             f"  title={{{_latex_escape(title.strip())}}},",
             f"  author={{{_format_authors(authors)}}},",
             f"  {vfield}={{{vvalue}}},"]
    for field in _EXTRA_FIELD_ORDER:
        value = extra.get(field)
        if not value:
            continue
        if field == "pages":
            value = normalize_bibtex_pages(value)
        lines.append(f"  {field}={{{value}}},")
    lines.append(f"  year={{{year}}}")
    if org:
        lines[-1] += ","
        lines.append(f"  organization={{{org}}}")
    lines.append("}")
    return "\n".join(lines)


def _eligible(paper):
    title = paper.get("title")
    authors = paper.get("authors")
    year = paper.get("year")
    conf = paper.get("conference")
    if not isinstance(conf, str) or conf.lower() not in VENUE:
        return False
    if not isinstance(title, str) or not title.strip():
        return False
    if not isinstance(authors, list) or not authors:
        return False
    if not all(isinstance(a, str) and a.strip() for a in authors):
        return False
    if not (isinstance(year, int) or (isinstance(year, str) and str(year).isdigit())):
        return False
    return True


def merge_bibtex_extra(paper, extra):
    """Fold newly-fetched `extra` fields into paper['bibtex'], reusing the
    cite key already present rather than recomputing keys/collisions across
    the whole file (assign_bibtex() does that, and is deliberately *not*
    used here — see postprocessing/backfill_bibtex_source.py). Returns True
    if the paper was updated; False if there's no existing bibtex to key off
    of (paper isn't eligible, e.g. missing authors) or extra is empty."""
    if not extra:
        return False
    existing = paper.get("bibtex")
    if not existing or "{" not in existing or not _eligible(paper):
        return False
    key = existing.split("{", 1)[1].split(",", 1)[0]
    conf = paper["conference"].lower()
    paper["bibtex_extra"] = extra
    paper["bibtex"] = _build_bibtex(
        conf, int(paper["year"]), paper["title"], paper["authors"], key, extra)
    return True


def assign_bibtex(papers):
    """Set a `bibtex` field on every eligible paper in the list, with cite keys
    made unique within this list. Papers missing title/authors/year are left
    without a `bibtex` field. Deterministic: re-running yields identical keys."""
    eligible = [p for p in papers if _eligible(p)]

    # group by base key, then suffix collisions deterministically
    groups = defaultdict(list)
    for p in eligible:
        conf = p["conference"].lower()
        bk = _base_cite_key(conf, int(p["year"]), p["title"], p["authors"])
        groups[bk].append(p)

    # A suffixed key can equal another paper's unsuffixed base key ("M+" ->
    # wang2025m + "a" vs "MA-LoT" -> wang2025ma), so unsuffixed keys are
    # reserved first and suffixes skip any key already taken.
    used = {bk for bk, group in groups.items() if len(group) == 1}
    keyed = [(group[0], bk) for bk, group in groups.items() if len(group) == 1]
    for bk in sorted(bk for bk, group in groups.items() if len(group) > 1):
        ordered = sorted(groups[bk], key=lambda p: (str(p.get("id", "")), p["title"]))
        i = 0
        for paper in ordered:
            while bk + _suffix(i) in used:
                i += 1
            used.add(bk + _suffix(i))
            keyed.append((paper, bk + _suffix(i)))
            i += 1

    for paper, key in keyed:
        paper["bibtex"] = _build_bibtex(
            paper["conference"].lower(), int(paper["year"]),
            paper["title"], paper["authors"], key,
            paper.get("bibtex_extra"))

    return papers
