"""Decide which tracks of a venue belong in the corpus.

The inclusion rule is docs/scope.md. Tracks the maintainer has already decided
are fixed rules below; Gemini judges only names that no rule matches. It may
answer "uncertain", which stops the run instead of silently dropping papers.

Decisions:
  include    collect under this venue
  separate   belongs to another venue or publication, not to this one. Whether
             that venue is collected is recorded in docs/scope.md
  exclude    not papers the corpus is for
  uncertain  a maintainer has to decide
"""

import json
import logging
import re
from typing import Callable, Dict, List, Optional, Tuple

from utils import create_gemini_model, llm_json_config

logger = logging.getLogger(__name__)

DECISIONS = ("include", "separate", "exclude", "uncertain")

Rule = Tuple[str, str, str]  # regular expression, decision, reason

_NOT_PAPERS = "docs/scope.md rule 3"

# First match wins; names are matched in lower case, whitespace collapsed.
_ACL_FAMILY_RULES: List[Rule] = [
    (r"^findings of the association for computational linguistics", "separate",
     "Findings: a venue of its own (decided 2026-12-26)"),
    (r"\btutorial", "exclude", _NOT_PAPERS),
    (r"doctoral consortium", "exclude", _NOT_PAPERS),
    (r"student (research )?(workshop|session)", "separate",
     "student research workshop; open in docs/scope.md"),
    (r"workshop", "separate", "co-located workshop; open in docs/scope.md"),
    (r"(system )?demonstrations?( track)?\W*$|\bdemo session$", "exclude",
     _NOT_PAPERS),
    (r"(annual meeting of the association for computational linguistics"
     r"|conference on empirical methods in natural language processing"
     r"|chapter of the association for computational linguistics"
     r"|international conference on computational linguistics).*"
     r"\b(long papers|short papers|long and short papers|industry track"
     r"|industry papers)\)?$",
     "include", "the conference's own long, short or industry papers"),
]

_FILED_UNDER_ACL = "held jointly with ACL; the papers are filed under ACL"

FIXED_RULES: Dict[str, List[Rule]] = {
    "acl": [
        (r"^the companion volume to the proceedings of 41st annual meeting"
         r"|^proceedings of the acl interactive poster and demonstration"
         r"|companion volume proceedings of the demo and poster sessions$",
         "include", "short papers and demos of 2003, 2004, 2005 and 2007"
         " (decided 2026-12-26)"),
        *_ACL_FAMILY_RULES,
    ],
    "emnlp": _ACL_FAMILY_RULES,
    "naacl": [
        (r"^sixth applied natural language processing conference$", "include",
         "ANLP-NAACL 2000, one combined conference; see docs/naacl.md"),
        *_ACL_FAMILY_RULES,
    ],
    "eacl": [
        (r"annual meeting of the association for computational linguistics",
         "separate", _FILED_UNDER_ACL),
        *_ACL_FAMILY_RULES,
    ],
    "coling": [
        (r"annual meeting of the association for computational linguistics"
         r"|^coling 1998|coling/acl 2006", "separate", _FILED_UNDER_ACL),
        (r"coling 1969: (index|bulletin)|: collection of abstracts", "exclude",
         "index, bulletins and abstracts (decided 2026-12-26)"),
        (r"^coling 1982 abstracts|: project notes$", "exclude",
         "abstracts and project notes; see docs/coling.md"),
        *_ACL_FAMILY_RULES,
    ],
    "ijcai": [
        (r"^main track$", "include", "main track"),
        (r"^survey track$", "include", "decided 2026-12-26"),
        (r"special track|^ai and |^ai for |^ai, arts|^ai4tech"
         r"|^human-cent(er|re)d ai|^evolution of the contours of ai"
         r"|^understanding intelligence and human-level ai", "include",
         "special track (decided 2026-12-26)"),
        (r"^machine learning [a-z]-[a-z]$|^search$|^uncertainty in ai$"
         r"|^late papers$", "include",
         "main-track papers the site lists under their own heading"),
        (r"^journal track|sister conferences?\b", "exclude",
         "short versions of papers published elsewhere, " + _NOT_PAPERS),
        (r"^demo|^doctoral consortium|^invited", "exclude", _NOT_PAPERS),
        (r"^early career", "exclude",
         "researchers' overviews of their own work, docs/scope.md rule 1"),
    ],
    "aaai": [
        (r"^(iaai|eaai)\b", "separate",
         "co-located conference; open in docs/scope.md"),
        (r"student abstract|consortium|demonstration", "exclude", _NOT_PAPERS),
        (r"^aaai (technical|special) track", "include", "AAAI full papers"),
        (r"^aaai journal track|^new faculty highlights"
         r"|^senior member presentation", "include",
         "collected since the first AAAI scrape; open in docs/scope.md"),
    ],
}

_SYSTEM_PROMPT = """\
You help maintain a corpus of AI/ML papers used for citation analysis, research
recommendation and dataset work. For one venue and year you get names of
tracks, proceedings volumes or sections. Judge from its name what each one
contains, and choose one decision:

- "include": peer-reviewed full papers (long, short or industry papers count)
  published as part of the named venue, that researchers are likely to cite.
  This holds for any track: special tracks, survey tracks, datasets and
  benchmarks tracks, position paper tracks and tracks new this year count as
  much as the main track.
- "separate": papers published by something other than the named venue, such as
  a co-located conference or workshop, another conference, or a companion
  publication with its own name.
- "exclude": no full papers, or papers published in full elsewhere: abstracts,
  demonstrations, tutorials, doctoral consortia, invited talks, prefaces, and
  short versions of journal or sister-conference papers.
- "uncertain": the name does not tell you which of the above applies, or one
  volume mixes full or short papers with material to exclude (for example
  "poster and demonstration sessions").

Not being the main track is never a reason to exclude. Do not guess: a wrong
"exclude" silently loses papers, while "uncertain" asks the maintainer.

Respond with a JSON object only, with one entry for every name given:
{
  "tracks": [
    {"name": "<exact name as given>", "decision": "<decision>",
     "reason": "<brief phrase>"}
  ]
}
"""


class UndecidedTracksError(RuntimeError):
    """Some tracks need a maintainer's decision before the year is scraped."""


def normalize_name(name: str) -> str:
    """Collapse whitespace runs, which the LLM does not echo back reliably.

    AAAI-23 has "AAAI Technical Track on  Machine Learning II" with two
    spaces; an exact comparison drops the whole section.
    """
    return " ".join(name.split())


def fixed_decision(venue: str, name: str) -> Optional[Dict]:
    """Return the maintainer's recorded decision on a track, if there is one."""
    text = normalize_name(name).lower()
    for pattern, decision, reason in FIXED_RULES.get(venue, []):
        if re.search(pattern, text):
            return {"name": name, "decision": decision, "reason": reason,
                    "decided_by": "rule"}
    return None


class TrackClassifier:
    """Apply the fixed rules, then ask Gemini about the remaining names."""

    def __init__(self, venue: str,
                 model_factory: Callable = create_gemini_model):
        self.venue = venue
        self._model_factory = model_factory
        self._model = None

    def classify(self, context: str, names: List[str]) -> List[Dict]:
        """Return one ``{name, decision, reason, decided_by}`` per name.

        Raises RuntimeError when the model is unavailable or leaves a name
        without a valid decision. Never substitutes a default.
        """
        decided = {name: fixed_decision(self.venue, name) for name in names}
        unknown = [name for name in decided if decided[name] is None]
        if unknown:
            answers = self._ask_model(context, unknown)
            for name in unknown:
                answer = answers.get(normalize_name(name).lower(), {})
                if answer.get("decision") not in DECISIONS:
                    raise RuntimeError(
                        f"{context}: no valid decision returned for {name!r}")
                decided[name] = {
                    "name": name, "decision": answer["decision"],
                    "reason": str(answer.get("reason") or ""),
                    "decided_by": "model"}
        return [decided[name] for name in names]

    def decide(self, context: str, names: List[str]) -> List[Dict]:
        """Like ``classify``, but stop the run if any track is uncertain."""
        entries = self.classify(context, names)
        for entry in entries:
            if entry["decision"] == "include":
                continue
            level = (logging.WARNING if entry["decided_by"] == "model"
                     else logging.INFO)
            logger.log(level, "%s: not collected (%s by %s): %s: %s", context,
                       entry["decision"], entry["decided_by"], entry["name"],
                       entry["reason"])
        uncertain = [e for e in entries if e["decision"] == "uncertain"]
        if uncertain:
            raise UndecidedTracksError(
                f"{context}: maintainer decision needed on "
                + "; ".join(f"{e['name']!r} ({e['reason']})" for e in uncertain)
                + ". Add a rule to scrapers/track_policy.py and record it in"
                  " docs/scope.md, then rerun.")
        return entries

    def _ask_model(self, context: str, names: List[str]) -> Dict[str, Dict]:
        if self._model is None:
            self._model = self._model_factory(_SYSTEM_PROMPT)
        if not self._model:
            raise RuntimeError(
                f"{context}: Gemini is not available to judge {names}")
        message = f"{context}\n\nNames:\n" + "\n".join(
            f"- {normalize_name(name)}" for name in names)
        try:
            response = self._model.generate_content(
                message, generation_config=llm_json_config())
            tracks = json.loads(response.text.strip())["tracks"]
            return {normalize_name(t["name"]).lower(): t for t in tracks}
        except Exception as exc:
            raise RuntimeError(
                f"{context}: track classification failed: {exc}") from exc
