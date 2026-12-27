import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, PropertyMock, patch

from bs4 import BeautifulSoup

import main
from automation.monitor import Monitor, StateStore, load_registry, save_snapshot
from scrapers.aaai import AAAIScraper
from scrapers.acl_anthology import ACLAnthologyScraper
from scrapers.base import BaseScraper
from scrapers.colt import COLTScraper
from scrapers.corl import CoRLScraper
from scrapers.cvpr import CVPRScraper
from scrapers.cvprfindings import CVPRFindingsScraper
from scrapers.iccv import ICCVScraper
from scrapers.iclr import ICLRScraper
from scrapers.jmlr import JMLRScraper
from scrapers.eccv import ECCVScraper
from scrapers.icml import ICMLScraper
from scrapers.neurips import NeurIPSScraper
from scrapers.ijcai import IJCAIScraper
from scrapers.aamas import AAMASScraper
from scrapers.colm import COLMScraper
from scrapers.ecai import ECAIScraper
from scrapers.aclfindings import ACLFindingsScraper
from scrapers.tacl import TACLScraper
from scrapers.tmlr import TMLRScraper
from scrapers.track_policy import TrackClassifier, UndecidedTracksError
from scrapers.openreview import OpenReviewClient
from scrapers.uai import UAIScraper
from postprocessing.backfill_missing_metadata_fields import enrich_papers
from postprocessing.check_unique_links import (
    find_problems, main as check_unique_links_main,
)
from postprocessing.aaai_issues import missing_issues
from postprocessing.generate_statistics import (
    format_years, render, render_readme_coverage, replace_generated_section,
    scan, undocumented_pdf_gaps,
)
from postprocessing.validate_year import validate
from utils import assign_bibtex, merge_bibtex_extra, parse_bibtex_fields


class BibtexTests(unittest.TestCase):
    def test_merge_bibtex_extra_preserves_existing_cite_key(self):
        # Simulates a stale suffix from a since-removed collision: the base
        # key would no longer need "a" if regenerated from scratch, but
        # merge_bibtex_extra must not silently change published keys.
        paper = {
            "id": "p1",
            "title": "A Useful Test",
            "authors": ["Ada Lovelace"],
            "year": 2026,
            "conference": "acl",
            "bibtex": "@inproceedings{lovelace2026usefula,\n"
                      "  title={A Useful Test},\n"
                      "  author={Lovelace, Ada},\n"
                      "  booktitle={Proceedings of the Annual Meeting of the "
                      "Association for Computational Linguistics},\n"
                      "  year={2026}\n}",
        }

        updated = merge_bibtex_extra(paper, {"pages": "1-21", "doi": "10.1/x"})

        self.assertTrue(updated)
        self.assertTrue(paper["bibtex"].startswith("@inproceedings{lovelace2026usefula,"))
        self.assertIn("pages={1--21}", paper["bibtex"])
        self.assertIn("doi={10.1/x}", paper["bibtex"])
        self.assertEqual(paper["bibtex_extra"], {"pages": "1-21", "doi": "10.1/x"})

    def test_assign_bibtex_suffix_never_collides_with_another_base_key(self):
        # "M+" and "Memory" both give base key wang2025m, so they are
        # suffixed; "MA-LoT" alone gives wang2025ma, which suffix "a" on the
        # first group would otherwise duplicate (seen in ICML 2025).
        def paper(pid, title):
            return {"id": pid, "title": title, "authors": ["Yu Wang"],
                    "year": 2025, "conference": "icml"}
        papers = [paper("p1", "M+: Extending Memory"),
                  paper("p2", "M: Memory Again"),
                  paper("p3", "MA-LoT: Lean Proofs")]

        assign_bibtex(papers)

        keys = [p["bibtex"].split("{", 1)[1].split(",", 1)[0] for p in papers]
        self.assertEqual(len(set(keys)), 3, keys)
        self.assertEqual(keys[2], "wang2025ma")

    def test_merge_bibtex_extra_no_op_without_existing_bibtex(self):
        paper = {"id": "p2", "title": "No Bibtex Yet", "authors": [], "year": 2026,
                  "conference": "acl"}

        updated = merge_bibtex_extra(paper, {"pages": "1-2"})

        self.assertFalse(updated)
        self.assertNotIn("bibtex_extra", paper)

    def test_bibtex_extra_enriches_and_overrides_venue_fields(self):
        paper = {
            "id": "u1",
            "title": "Useful Test",
            "authors": ["Ada Lovelace"],
            "year": 2026,
            "conference": "icml",
            "bibtex_extra": {
                "booktitle": "Proceedings of the 41st International Conference on Machine Learning",
                "pages": "31–80",
                "organization": "PMLR",
            },
        }

        assign_bibtex([paper])

        self.assertIn("booktitle={Proceedings of the 41st International Conference on Machine Learning}",
                       paper["bibtex"])
        self.assertIn("pages={31--80}", paper["bibtex"])
        self.assertIn("organization={PMLR}", paper["bibtex"])

    def test_parse_bibtex_fields_handles_quoted_and_braced_values(self):
        raw = (
            '@inproceedings{key,\n'
            '  title = "A {Nested} Title",\n'
            '  pages = {1--21},\n'
            '  month = jul,\n'
            '}'
        )

        fields = parse_bibtex_fields(raw)

        self.assertEqual(fields["title"], "A {Nested} Title")
        self.assertEqual(fields["pages"], "1--21")
        self.assertNotIn("month", fields)  # bareword values are skipped

    def test_generation_accepts_case_normalized_conference(self):
        paper = {
            "id": "u1",
            "title": "Useful Test",
            "authors": ["Ada Lovelace"],
            "year": 2026,
            "conference": "UAI",
        }

        assign_bibtex([paper])

        self.assertTrue(paper["bibtex"].startswith("@inproceedings{"))
        self.assertIn("Conference on Uncertainty", paper["bibtex"])

    def test_collision_keys_are_deterministic(self):
        papers = [
            {"id": pid, "title": "A Useful Test", "authors": ["Ada Lovelace"],
             "year": 2026, "conference": "acl"}
            for pid in ("b", "a")
        ]

        assign_bibtex(papers)

        by_id = {paper["id"]: paper["bibtex"].split("{", 1)[1].split(",", 1)[0]
                 for paper in papers}
        self.assertEqual(by_id, {
            "a": "lovelace2026usefula",
            "b": "lovelace2026usefulb",
        })


class EnrichmentTests(unittest.TestCase):
    def test_grobid_fills_abstract_and_authors_with_provenance(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            xml_path = root / "grobid/acl/2026/p.grobid.tei.xml"
            xml_path.parent.mkdir(parents=True)
            xml_path.write_text(
                '<TEI xmlns="http://www.tei-c.org/ns/1.0">'
                '<teiHeader><fileDesc><sourceDesc><biblStruct><analytic>'
                '<author><persName><forename>Ada</forename>'
                '<surname>Lovelace</surname></persName></author>'
                '</analytic></biblStruct></sourceDesc></fileDesc>'
                '<profileDesc><abstract><p>We recover the abstract from GROBID output.</p></abstract>'
                '</profileDesc></teiHeader></TEI>',
                encoding="utf-8")
            paper = {
                "id": "p", "authors": [], "abstract": "",
                "pdf_path": "papers/acl/2026/p.pdf",
            }

            report = enrich_papers(
                [paper], root / "grobid", root / "nougat")

        self.assertEqual(paper["abstract"], "We recover the abstract from GROBID output.")
        self.assertEqual(paper["abstract_source"], "grobid")
        self.assertEqual(paper["authors"], ["Ada Lovelace"])
        self.assertEqual(paper["authors_source"], "grobid")
        self.assertEqual(report["filled"]["abstract"]["grobid"], 1)

    def test_nougat_is_used_when_grobid_is_unavailable(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            md_path = root / "nougat/acl/2026/p.md"
            md_path.parent.mkdir(parents=True)
            md_path.write_text(
                "# Paper title\nAda Lovelace, Alan Turing\n\n"
                "###### Abstract\nWe fall back to the Nougat markdown abstract.\n\n## 1 Introduction\nBody",
                encoding="utf-8")
            paper = {
                "id": "p", "authors": [], "abstract": "",
                "pdf_path": "papers/acl/2026/p.pdf",
            }

            enrich_papers([paper], root / "grobid", root / "nougat")

        self.assertEqual(paper["abstract"], "We fall back to the Nougat markdown abstract.")
        self.assertEqual(paper["abstract_source"], "nougat")
        self.assertEqual(paper["authors_source"], "nougat")

    def test_garbled_grobid_abstract_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            xml_path = root / "grobid/coling/2002/p.grobid.tei.xml"
            xml_path.parent.mkdir(parents=True)
            xml_path.write_text(
                '<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader>'
                '<profileDesc><abstract><p>V d e ) 8 gf h C 2 Ci 2j dk gk '
                'rl 0m S Tn o 8 qp i r 8s</p></abstract></profileDesc>'
                '</teiHeader></TEI>',
                encoding="utf-8")
            paper = {
                "id": "p", "authors": ["Ada Lovelace"], "abstract": "",
                "pdf_path": "papers/coling/2002/p.pdf",
            }

            report = enrich_papers([paper], root / "grobid", root / "nougat")

        self.assertEqual(paper["abstract"], "")
        self.assertNotIn("abstract_source", paper)
        self.assertEqual(report["unfilled"]["abstract"],
                         [("p", "extracted text failed quality check")])


class CompletenessTests(unittest.TestCase):
    def _complete_paper(self):
        return {
            "id": "p", "title": "Title", "authors": ["Ada Lovelace"],
            "abstract": "Abstract", "year": 2026, "conference": "acl",
            "url": "https://example.test/p", "pdf_url": "https://example.test/p.pdf",
            "pdf_path": "papers/acl/2026/p.pdf", "bibtex": "@inproceedings{x}",
        }

    def test_valid_pdf_is_complete(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            pdf = root / "papers/acl/2026/p.pdf"
            pdf.parent.mkdir(parents=True)
            pdf.write_bytes(b"%PDF-1.7\n%%EOF")
            with patch.object(main, "DATA_ROOT", root):
                issues = main.completeness_issues([self._complete_paper()])

        self.assertEqual(issues, {})

    def test_missing_metadata_and_invalid_pdf_are_reported(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            pdf = root / "papers/acl/2026/p.pdf"
            pdf.parent.mkdir(parents=True)
            pdf.write_bytes(b"not a pdf")
            paper = self._complete_paper()
            paper["abstract"] = ""
            with patch.object(main, "DATA_ROOT", root):
                issues = main.completeness_issues([paper])

        self.assertEqual(issues, {"abstract": 1, "invalid_pdf": 1})

    def test_truncated_pdf_is_incomplete(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            pdf = root / "papers/acl/2026/p.pdf"
            pdf.parent.mkdir(parents=True)
            pdf.write_bytes(b"%PDF-1.7\n" + b"x" * 4096)
            with patch.object(main, "DATA_ROOT", root):
                issues = main.completeness_issues([self._complete_paper()])

        self.assertEqual(issues, {"invalid_pdf": 1})

    def test_metadata_level_accepts_provisional_record_without_pdf(self):
        paper = self._complete_paper()
        paper.update(
            publication_status="provisional", pdf_url="", pdf_path="")

        issues = main.completeness_issues(
            [paper], require_pdfs=True, level="metadata")

        self.assertEqual(issues, {})
        self.assertEqual(
            main.completeness_issues(
                [paper], require_pdfs=True, level="archival"),
            {"pdf_url": 1, "provisional": 1, "pdf_path": 1})


    def test_erratum_without_abstract_is_complete(self):
        erratum = self._complete_paper()
        erratum.update(title="Erratum: Title", abstract="", pdf_path="")
        ordinary = dict(erratum, id="q", title="Title")

        issues = main.completeness_issues(
            [erratum, ordinary], require_pdfs=False, level="archival")

        self.assertEqual(issues, {"abstract": 1})


class SourceLifecycleTests(unittest.TestCase):
    def test_icml_2026_falls_back_to_accepted_openreview_papers(self):
        scraper = ICMLScraper()
        accepted = {
            "id": "accepted-paper",
            "content": {
                "title": {"value": "A Useful Paper"},
                "authors": {"value": ["Ada Lovelace"]},
                "abstract": {"value": "Abstract"},
                "venueid": {"value": "ICML.cc/2026/Conference"},
                "pdf": {"value": "/pdf/accepted-paper.pdf"},
            },
        }

        with patch.object(scraper, "_get_volume_for_year", return_value=None), \
                patch.object(
                    scraper._openreview, "get_notes", return_value=[accepted]
                ) as get_notes:
            urls = scraper.get_paper_urls(2026)

        get_notes.assert_called_once_with(
            "ICML.cc/2026/Conference/-/Submission",
            "ICML.cc/2026/Conference",
        )
        self.assertEqual(
            urls,
            ["https://openreview.net/forum?id=accepted-paper"],
        )
        paper = scraper.parse_paper(urls[0])
        self.assertEqual(paper["metadata_source"], "openreview")
        self.assertEqual(paper["publication_status"], "provisional")
        self.assertEqual(
            paper["pdf_url"],
            "https://openreview.net/pdf/accepted-paper.pdf",
        )

    def test_corl_2026_uses_accepted_openreview_papers_with_arxiv_fallback(self):
        scraper = CoRLScraper()
        def note(paper_id, pdf):
            content = {
                "title": {"value": f"Paper {paper_id}"},
                "authors": {"value": ["Ada Lovelace"]},
                "abstract": {"value": "Abstract"},
                "venueid": {"value": "robot-learning.org/CoRL/2026/Conference"},
            }
            if pdf:
                content["pdf"] = {"value": f"/pdf/{paper_id}.pdf"}
            return {"id": paper_id, "content": content}

        with patch.object(
                scraper._openreview, "get_notes",
                return_value=[note("withPdf", True), note("S3FVTypVnZ", False)],
        ) as get_notes:
            urls = scraper.get_paper_urls(2026)

        get_notes.assert_called_once_with(
            "robot-learning.org/CoRL/2026/Conference/-/Submission",
            "robot-learning.org/CoRL/2026/Conference",
        )
        with_pdf = scraper.parse_paper(urls[0])
        fallback = scraper.parse_paper(urls[1])
        self.assertEqual(with_pdf["publication_status"], "provisional")
        self.assertEqual(
            with_pdf["pdf_url"], "https://openreview.net/pdf/withPdf.pdf")
        self.assertEqual(
            scraper.pdf_request_headers(with_pdf), scraper._openreview.headers)
        self.assertEqual(
            fallback["pdf_url"], "https://arxiv.org/pdf/2611.10061.pdf")
        self.assertEqual(fallback["pdf_source"], "arxiv")
        self.assertEqual(scraper.pdf_request_headers(fallback), {})

    def test_neurips_without_proceedings_reads_every_openreview_track(self):
        scraper = NeurIPSScraper()
        notes_by_venue = {
            "NeurIPS.cc/2026/Conference": [{
                "id": "mainPaper", "content": {
                    "title": {"value": "Main Paper"},
                    "authors": {"value": ["Ada Lovelace"]},
                    "abstract": {"value": "Abstract"},
                    "venueid": {"value": "NeurIPS.cc/2026/Conference"},
                    "venue": {"value": "NeurIPS 2026 spotlight"},
                    "pdf": {"value": "/pdf/abc.pdf"},
                }}],
            "NeurIPS.cc/2026/Evaluations_and_Datasets_Track": [{
                "id": "edPaper", "content": {
                    "title": {"value": "Benchmark Paper"},
                    "authors": {"value": ["Grace Hopper"]},
                    "abstract": {"value": "Abstract"},
                    "venueid": {"value":
                        "NeurIPS.cc/2026/Evaluations_and_Datasets_Track"},
                    "pdf": {"value": "/pdf/def.pdf"},
                }}],
        }

        def get_notes(invitation, venue_id):
            self.assertEqual(invitation, f"{venue_id}/-/Submission")
            return notes_by_venue.get(venue_id, [])

        listing = Mock(content=b"<html></html>")
        with patch.object(scraper.session, "get", return_value=listing), \
                patch.object(scraper._openreview, "get_notes",
                             side_effect=get_notes) as fetched, \
                patch.object(scraper, "_get_papercopilot_papers") as papercopilot:
            urls = scraper.get_paper_urls(2026)

        papercopilot.assert_not_called()
        self.assertEqual(
            {call.args[1] for call in fetched.call_args_list},
            {"NeurIPS.cc/2026/Conference",
             "NeurIPS.cc/2026/Datasets_and_Benchmarks_Track",
             "NeurIPS.cc/2026/Evaluations_and_Datasets_Track",
             "NeurIPS.cc/2026/Position_Paper_Track"})
        self.assertEqual(urls, [
            "https://openreview.net/forum?id=mainPaper",
            "https://openreview.net/forum?id=edPaper"])
        paper = scraper.parse_paper(urls[0])
        self.assertEqual(paper["publication_status"], "provisional")
        self.assertEqual(paper["status"], "Spotlight")
        self.assertEqual(paper["pdf_url"], "https://openreview.net/pdf/abc.pdf")

    def test_neurips_listing_follows_same_year_sub_listings(self):
        # NeurIPS 2025's year page lists only the Creative AI Track and
        # links the main conference volume as a separate listing.
        scraper = NeurIPSScraper()
        base = "https://papers.nips.cc/paper_files/paper/2025"
        pages = {
            base: (
                b'<a href="/paper_files/paper/2025/hash/aaa-Abstract-'
                b'Creative_AI_Track.html">A</a>'
                b'<a href="/paper_files/paper/2025/vol38-main-conference">'
                b'Main</a><a href="/paper_files/paper/2024">2024</a>'),
            f"{base}/vol38-main-conference": (
                b'<a href="/paper_files/paper/2025/hash/bbb-Abstract-'
                b'Conference.html">B</a>'
                b'<a href="/paper_files/paper/2025/hash/aaa-Abstract-'
                b'Creative_AI_Track.html">A</a>'),
        }

        def get(url, **kwargs):
            return Mock(content=pages[url.rstrip("/")])

        with patch.object(scraper.session, "get", side_effect=get) as fetched, \
                patch.object(scraper, "_get_openreview_urls") as openreview:
            urls = scraper.get_paper_urls(2025)

        openreview.assert_not_called()
        self.assertEqual(
            [call.args[0].rstrip("/") for call in fetched.call_args_list],
            [base, f"{base}/vol38-main-conference"])
        self.assertEqual(urls, [
            f"{base}/hash/aaa-Abstract-Creative_AI_Track.html",
            f"{base}/hash/bbb-Abstract-Conference.html"])

    def test_neurips_authenticates_only_openreview_pdf_requests(self):
        scraper = NeurIPSScraper()
        with patch.object(OpenReviewClient, "headers",
                          new_callable=PropertyMock,
                          return_value={"Authorization": "Bearer t"}):
            self.assertEqual(
                scraper.pdf_request_headers(
                    {"pdf_url": "https://openreview.net/pdf/abc.pdf"}),
                {"Authorization": "Bearer t"})
            self.assertEqual(
                scraper.pdf_request_headers({
                    "pdf_url": "https://papers.nips.cc/paper_files/paper/2026/"
                               "file/abc-Paper-Conference.pdf"}),
                {})

    def test_neurips_proceedings_records_are_archival(self):
        scraper = NeurIPSScraper()
        page = Mock(content=(
            b'<h1 class="paper-title">A Paper</h1>'
            b'<p class="paper-authors">Ada Lovelace</p>'))
        url = ("https://papers.nips.cc/paper_files/paper/2026/hash/"
               "abc-Abstract-Conference.html")
        with patch.object(scraper.session, "get", return_value=page), \
                patch.object(scraper, "_fetch_bibtex_extra", return_value={}):
            paper = scraper.parse_paper(url)

        self.assertEqual(paper["publication_status"], "archival")
        self.assertEqual(paper["source_ids"], {"nips_proceedings": "abc"})

    def test_proceedings_scrapers_tag_records_archival(self):
        # Every scraper whose source is the venue's proceedings must say so:
        # BaseScraper._merge_record only lets an "archival" record replace a
        # provisional (pre-proceedings) one and its PDF.
        def make(cls, *args):
            with patch("scrapers.aaai.create_gemini_model", return_value=None), \
                    patch("scrapers.acl_anthology.create_gemini_model",
                          return_value=None):
                return cls(*args)

        cases = [
            (make(AAAIScraper),
             "https://ojs.aaai.org/index.php/AAAI/article/view/1"),
            (make(ACLAnthologyScraper, "acl"),
             "https://aclanthology.org/2025.acl-long.1/"),
            (make(TACLScraper), "https://aclanthology.org/2026.tacl-1.1/"),
            (make(COLTScraper), "https://proceedings.mlr.press/v291/doe25a.html"),
            (make(CVPRScraper),
             "https://openaccess.thecvf.com/content/CVPR2025/html/"
             "Doe_A_Paper_CVPR_2025_paper.html"),
            (make(ICCVScraper),
             "https://openaccess.thecvf.com/content/ICCV2025/html/"
             "Doe_A_Paper_ICCV_2025_paper.html"),
            (make(JMLRScraper), "https://www.jmlr.org/papers/v26/24-0001.html"),
            (make(UAIScraper), "https://proceedings.mlr.press/v286/doe25a.html"),
        ]
        for scraper, url in cases:
            with self.subTest(scraper=type(scraper).__name__), \
                    patch.object(scraper.session, "get",
                                 return_value=Mock(content=b"<html></html>")), \
                    patch.object(type(scraper), "_extract_title",
                                 return_value="A Useful Paper"):
                for helper in ("_extract_bibtex_extra", "_fetch_bibtex_extra"):
                    if hasattr(scraper, helper):
                        patch.object(scraper, helper, return_value={}).start()
                try:
                    paper = scraper.parse_paper(url)
                finally:
                    patch.stopall()
                self.assertEqual(paper["publication_status"], "archival")

    def test_uai_legacy_auai_records_are_archival(self):
        html = '''<table><tr><td><a href='http://auai.org/uai2017/proceedings/papers/65.pdf'>pdf</a></td>
                 <td><h5>ID: 65</h5><h4>A Fast Eigensolver</h4>Ada Lovelace</td></tr></table>'''
        [paper] = UAIScraper()._legacy_extract_all_papers(
            BeautifulSoup(html, "html.parser"), 2017, "https://www.auai.org/listing")
        self.assertEqual(paper["publication_status"], "archival")

    def test_iclr_records_are_archival_including_cached_ones(self):
        # ICLR's OpenReview release is its final publication; there are no
        # later proceedings to upgrade to.
        with patch.object(ICLRScraper, "_login_openreview", return_value=None):
            scraper = ICLRScraper()
        note = {"id": "abc", "content": {
            "title": {"value": "A Useful Paper"},
            "authors": {"value": ["Ada Lovelace"]},
            "venue": {"value": "ICLR 2025 Poster"},
        }}
        url = "https://openreview.net/forum?id=abc"
        self.assertEqual(
            scraper._note_to_paper(note, url)["publication_status"], "archival")
        # A record from the pre-change disk cache carries no tag.
        scraper._paper_cache["cached"] = {"id": "cached", "title": "Old"}
        paper = scraper.parse_paper("https://openreview.net/forum?id=cached")
        self.assertEqual(paper["publication_status"], "archival")

    def test_openreview_client_requests_json(self):
        session = Mock()
        response = Mock()
        response.json.return_value = {"notes": []}
        session.get.return_value = response
        client = OpenReviewClient(session)
        client._login_attempted = True

        client.get_notes("invitation", "venue")

        self.assertEqual(
            session.get.call_args.kwargs["headers"]["Accept"],
            "application/json")

    def test_archival_source_merges_without_changing_stable_id(self):
        existing = {
            "id": "openreview-id", "title": "A Useful Paper",
            "authors": ["Ada Lovelace"], "abstract": "Draft",
            "metadata_source": "openreview", "source_id": "openreview-id",
            "source_ids": {"openreview": "openreview-id"},
            "publication_status": "provisional",
        }
        incoming = {
            "id": "lovelace26a", "title": "A Useful Paper",
            "authors": ["Ada Lovelace"], "abstract": "Camera ready",
            "metadata_source": "pmlr", "source_id": "lovelace26a",
            "source_ids": {"pmlr": "lovelace26a"},
            "publication_status": "archival",
        }

        self.assertTrue(
            BaseScraper._identity_keys(existing) &
            BaseScraper._identity_keys(incoming))
        BaseScraper._merge_record(existing, incoming)

        self.assertEqual(existing["id"], "openreview-id")
        self.assertEqual(existing["abstract"], "Camera ready")
        self.assertEqual(existing["source_ids"], {
            "openreview": "openreview-id", "pmlr": "lovelace26a"})
        self.assertEqual(existing["publication_status"], "archival")

    def test_same_provisional_source_refreshes_changed_metadata(self):
        existing = {
            "id": "paper", "title": "Old title", "authors": ["Ada"],
            "abstract": "Old abstract", "metadata_source": "openreview",
            "source_id": "paper", "publication_status": "provisional",
        }
        incoming = dict(existing, title="Camera-ready title",
                        abstract="Camera-ready abstract")

        BaseScraper._merge_record(existing, incoming)

        self.assertEqual(existing["title"], "Camera-ready title")
        self.assertEqual(existing["abstract"], "Camera-ready abstract")

    def test_archival_upgrade_redownloads_pdf_even_though_one_already_exists(self):
        # A provisional (OpenReview) record already has a PDF on disk. Once
        # the canonical archival source (PMLR) becomes available and the
        # scraper re-runs, the merge upgrades every metadata field to the
        # canonical version -- but before this fix, the *PDF file* was left
        # untouched forever because the redownload check only looked at
        # whether pdf_path was already set, not at whether the record had
        # just been promoted from provisional to archival.
        existing = {
            "id": "openreview-id", "title": "A Useful Paper",
            "url": "https://openreview.net/forum?id=x",
            "authors": ["Ada Lovelace"], "abstract": "Draft",
            "metadata_source": "openreview", "source_id": "openreview-id",
            "source_ids": {"openreview": "openreview-id"},
            "publication_status": "provisional",
            "pdf_url": "https://openreview.net/pdf/x.pdf",
            "pdf_path": "papers/icml/2026/old.pdf", "pdf_downloaded": True,
            "year": 2026, "conference": "icml",
        }

        class FakeArchivalScraper(BaseScraper):
            NAME = "Fake"
            BASE_URL = "https://example.test/"

            def get_paper_urls(self, year):
                return ["https://proceedings.mlr.press/v999/lovelace26a.html"]

            def parse_paper(self, url):
                return {
                    "id": "lovelace26a", "title": "A Useful Paper",
                    "authors": ["Ada Lovelace"], "abstract": "Camera ready",
                    "metadata_source": "pmlr", "source_id": "lovelace26a",
                    "source_ids": {"pmlr": "lovelace26a"},
                    "publication_status": "archival",
                    "pdf_url":
                        "https://proceedings.mlr.press/v999/lovelace26a.pdf",
                    "url": url,
                }

        scraper = FakeArchivalScraper("icml")
        downloaded = []
        scraper.download_pdf = (
            lambda paper, year, overwrite=False:
                downloaded.append((paper["id"], overwrite)) or True)

        with patch("scrapers.base.load_papers", return_value=[existing]), \
                patch("scrapers.base.save_papers"), \
                patch("scrapers.base.assign_bibtex"), \
                patch.object(BaseScraper, "_has_valid_local_pdf",
                             return_value=True):
            papers = scraper.scrape_year(2026, download_pdfs=True, resume=True)

        self.assertEqual(len(papers), 1)
        self.assertEqual(papers[0]["id"], "openreview-id")
        self.assertEqual(papers[0]["publication_status"], "archival")
        self.assertEqual(papers[0]["pdf_url"],
                          "https://proceedings.mlr.press/v999/lovelace26a.pdf")
        self.assertEqual(downloaded, [("openreview-id", True)])

    def test_authorless_paper_is_skipped(self):
        # Some venues expose non-paper front matter (an author index, table
        # of contents, ...) through the same listing as real papers. These
        # have a title but no authors, can never get a real bibtex, and
        # aren't citable -- skip them like a failed parse rather than saving
        # a permanent junk record.
        class FakeFrontMatterScraper(BaseScraper):
            NAME = "Fake"
            BASE_URL = "https://example.test/"

            def get_paper_urls(self, year):
                return ["https://example.test/author-index"]

            def parse_paper(self, url):
                return {"id": "author-index", "title": "Author Index",
                        "authors": [], "url": url}

        scraper = FakeFrontMatterScraper("acl")

        with patch("scrapers.base.load_papers", return_value=[]), \
                patch("scrapers.base.save_papers") as save_papers, \
                patch("scrapers.base.assign_bibtex"):
            papers = scraper.scrape_year(2026, download_pdfs=False, resume=True)

        self.assertEqual(papers, [])
        save_papers.assert_called_once_with([], "acl", 2026)

    def test_save_papers_updates_pdf_completeness_index(self):
        # The dashboard reads this sidecar instead of the full metadata
        # corpus (see automation/agent_dashboard.py::read_pdf_completeness_
        # index) -- save_papers must keep it current from the same
        # in-memory paper list it just wrote, for every venue/year, without
        # clobbering entries for other venues/years already in the file.
        from utils import save_papers

        with tempfile.TemporaryDirectory() as temp:
            metadata_dir = Path(temp) / "metadata"
            with patch("config.METADATA_DIR", metadata_dir):
                save_papers(
                    [{"id": "a", "pdf_path": "papers/icml/2026/a.pdf"}],
                    "icml", 2026)
                save_papers([{"id": "b", "pdf_path": None}], "icml", 2025)
                save_papers(
                    [{"id": "c", "pdf_path": "papers/aistats/2026/c.pdf"}],
                    "aistats", 2026)

            index = json.loads(
                (metadata_dir / "pdf_completeness.v1.json").read_text())

        self.assertEqual(index["schema_version"], 1)
        self.assertEqual(index["completeness"], {
            "icml": {"2026": True, "2025": False},
            "aistats": {"2026": True},
        })

    def test_openreview_note_preserves_provenance_and_direct_pdf(self):
        note = {
            "id": "paper-id",
            "content": {
                "title": {"value": "A Useful Paper"},
                "authors": {"value": ["Ada Lovelace"]},
                "abstract": {"value": "Abstract"},
                "venue": {"value": "ICML 2026 spotlight"},
                "pdf": {"value": "/pdf/hash.pdf"},
            },
        }

        paper = OpenReviewClient(None).note_to_paper(note)

        self.assertEqual(paper["pdf_url"], "https://openreview.net/pdf/hash.pdf")
        self.assertEqual(paper["status"], "Spotlight")
        self.assertEqual(paper["publication_status"], "provisional")

    def test_neurips_2021_includes_the_datasets_and_benchmarks_site(self):
        site = "https://datasets-benchmarks-proceedings.neurips.cc"
        path = "/paper_files/paper/2021/hash/013d-Abstract-round1.html"
        main = Mock(content=b'<a href="/paper_files/paper/2021/hash/'
                            b'000c-Abstract.html">M</a>')
        track = Mock(content=f'<a href="{path}">D</a>'.encode())
        page = Mock(content=b"""<h4>Garments</h4><p>Part of</p>
          <div><a href="/paper_files/paper/60-/bibtex">Bibtex</a>
          <a href="/paper_files/paper/2021/file/013d-Paper-round1.pdf">Paper</a>
          <a href="https://openreview.net/forum?id=Pq8F">Reviews</a>
          <a href="/paper_files/paper/2021/file/013d-Supplemental-round1.zip">S</a>
          </div><h4>Authors</h4><p><i>Ada L, Alan T</i></p>
          <h4>Abstract</h4><p><p>We propose.</p></p>""")
        bibtex = Mock(text="@inproceedings{x,\n editor = {J. V and S. Y},\n}")
        scraper = NeurIPSScraper()
        scraper.session = Mock()
        scraper.session.get.side_effect = [main, track, page, bibtex]

        urls = scraper.get_paper_urls(2021)
        self.assertEqual(urls[1], site + path)
        paper = scraper.parse_paper(urls[1])
        self.assertEqual(
            (paper["id"], paper["title"], paper["authors"], paper["abstract"]),
            ("013d-round1", "Garments", ["Ada L", "Alan T"], "We propose."))
        self.assertEqual(paper["pdf_url"], site +
                         "/paper_files/paper/2021/file/013d-Paper-round1.pdf")
        self.assertEqual(paper["bibtex_extra"]["editor"], "J. V and S. Y")

        scraper.session.get.side_effect = [main, None]
        with self.assertRaises(RuntimeError):
            scraper.get_paper_urls(2021)

    def test_ijcai_accepted_list_parser(self):
        html = b'''<ol><li class="ij-paper">
          <span class="ij-pid">#29</span>
          <h3 class="ij-ptitle">A Useful Paper</h3>
          <div><span class="ij-author">Ada Lovelace</span></div>
          <div class="ij-abstract">Useful abstract.</div>
          <span class="ij-kw" title="Machine Learning - Theory">Theory</span>
        </li></ol>'''

        papers = IJCAIScraper._parse_accepted_list(
            html, 2026,
            "https://2026.ijcai.org/accepted-papers/?ijtrack=main-track")

        self.assertEqual(len(papers), 1)
        self.assertEqual(papers[0]["id"], "2026-accepted-29")
        self.assertEqual(
            IJCAIScraper._extract_accepted_id(papers[0]["url"]),
            "2026-accepted-29")
        self.assertEqual(papers[0]["authors"], ["Ada Lovelace"])
        self.assertEqual(papers[0]["publication_status"], "provisional")

    def test_ijcai_redesigned_paper_page_parser(self):
        soup = BeautifulSoup("""
          <h1 class="article__title">A Useful Paper</h1>
          <p class="article__authors">
            <span title="Oxford"><a href="/a">Ada Lovelace</a></span>,
            <span title="Munich"><a href="/b">Jan K\u0159et\u00ednsk\u00fd</a></span>
          </p>
          <a class="action action--pdf" href="/proceedings/2026/0001.pdf">PDF</a>
          <a class="action action--bib" href="/proceedings/2026/bibtex/1">Bib</a>
          <div class="article__abstract">
            <p class="eyebrow">Abstract</p>
            <p>Useful   abstract.</p>
          </div>
          <h1>1 Introduction</h1><h2>1.1 Background</h2>
        """, "html.parser")
        scraper = IJCAIScraper.__new__(IJCAIScraper)
        url = "https://www.ijcai.org/proceedings/2026/1"

        self.assertEqual(scraper._extract_title(soup), "A Useful Paper")
        self.assertEqual(scraper._extract_authors(soup),
                         ["Ada Lovelace", "Jan K\u0159et\u00ednsk\u00fd"])
        self.assertEqual(scraper._extract_abstract(soup), "Useful abstract.")
        self.assertEqual(scraper._extract_pdf_url(soup, url),
                         "https://www.ijcai.org/proceedings/2026/0001.pdf")

    def test_ijcai_reads_the_2026_12_paper_page_markup(self):
        page = Mock(content=b"""<h1 class="article__title">T</h1>
          <p class="article__authors"><span title="X"><a href="/a">Ada L</a></span></p>
          <div class="article__actions">
            <a class="action" href="/proceedings/2018/0755.pdf">Download</a>
            <a class="action" href="/proceedings/2018/bibtex/755">BibTeX</a>
            <a class="action" href="#cite">Cite</a></div>
          <section class="article__abstract"><h2>Abstract</h2><p>We propose.</p>
          </section>""")
        bib = Mock(text="@inproceedings{x,\n  doi = {10.24963/ijcai.2018/755},\n}")
        scraper = IJCAIScraper()
        scraper.session = Mock()
        scraper.session.get.side_effect = [page, bib]
        paper = scraper.parse_paper("https://www.ijcai.org/proceedings/2018/755")
        self.assertEqual(paper["abstract"], "We propose.")
        self.assertEqual(paper["pdf_url"],
                         "https://www.ijcai.org/proceedings/2018/0755.pdf")
        self.assertEqual(paper["bibtex_extra"]["doi"], "10.24963/ijcai.2018/755")

    def test_ijcai_authors_without_recorded_affiliation(self):
        soup = BeautifulSoup("""
          <p class="article__authors">
            <span title="Oxford"><a href="/a">Ada Lovelace</a></span>,
            <a href="/b">Alan Turing</a>
          </p>""", "html.parser")
        scraper = IJCAIScraper.__new__(IJCAIScraper)

        self.assertEqual(scraper._extract_authors(soup),
                         ["Ada Lovelace", "Alan Turing"])

    def test_ijcai_redesigned_listing_keeps_only_relevant_tracks(self):
        html = b"""
          <div class="section"><div class="section_title"><h3>Main Track</h3></div>
            <div class="subsection"><div class="paper_wrapper paper-row">
              <a class="title" href="/proceedings/2026/1">Kept</a>
              <div class="details">Pages 3-11</div>
              <a class="button" href="/proceedings/2026/1">Details</a>
              <a class="button" href="/proceedings/2026/0001.pdf">PDF</a>
            </div></div></div>
          <div class="section"><div class="section_title"><h3>Demo Track</h3></div>
            <div class="subsection"><div class="paper_wrapper paper-row">
              <a class="title" href="/proceedings/2026/900">Dropped</a>
            </div></div></div>"""
        scraper = IJCAIScraper.__new__(IJCAIScraper)
        scraper.base_url = "https://www.ijcai.org"
        scraper.session = Mock()
        scraper.session.get.return_value = Mock(content=html)
        scraper.get_track_names = lambda year: ["main track", "demo track"]
        scraper._get_relevant_tracks = lambda year, tracks: ["main track"]

        self.assertEqual(scraper.get_paper_urls(2026),
                         ["https://www.ijcai.org/proceedings/2026/1"])

    def test_ijcai_reads_the_2026_12_listing_markup(self):
        html = b"""<div class="proceedings"><div class="section">Preface</div></div>
          <section class="section"><h2 class="volume-section">Main Track</h2>
            <section class="subsection"><h3 class="volume-subsection">ML</h3>
              <ul class="paper-list"><li class="paper_wrapper paper-row">
                <a class="title" href="/proceedings/2018/5">Kept</a></li></ul>
            </section></section>
          <section class="section"><h2 class="volume-section">Survey track</h2>
            <ul class="paper-list"><li class="paper_wrapper paper-row">
              <a class="title" href="/proceedings/2018/755">Survey</a></li></ul>
            </section>
          <section class="section"><h2 class="volume-section">Demos</h2>
            <ul class="paper-list"><li class="paper_wrapper paper-row">
              <a class="title" href="/proceedings/2018/900">Dropped</a></li></ul>
            </section>"""
        scraper = IJCAIScraper()
        scraper.session = Mock()
        scraper.session.get.return_value = Mock(content=html)
        with tempfile.TemporaryDirectory() as tmp, \
                patch("scrapers.ijcai._LABELED_PATH", Path(tmp) / "t.json"):
            urls = scraper.get_paper_urls(2018)
        self.assertEqual([u.rsplit("/", 1)[1] for u in urls], ["5", "755"])

    def test_ijcai_honors_robots_crawl_delay(self):
        self.assertGreaterEqual(IJCAIScraper().session.delay, 10)

    def test_eccv_2026_falls_back_to_virtual_site_posters(self):
        scraper = ECCVScraper()
        ecva = Mock(content=b'<button class="accordion">ECCV 2024 Papers</button>'
                            b'<div class="accordion-content"></div>')
        listing = Mock(content=b'''<noscript><ul>
          <li><a href="/virtual/2026/poster/4784">A Useful Paper</a></li>
          <li><a href="/virtual/2026/poster/4784">A Useful Paper</a></li>
          <li><a href="/virtual/2024/poster/1">Old Paper</a></li>
          <li><a href="/virtual/2026/events/oral">Orals</a></li>
        </ul></noscript>''')

        with patch.object(scraper.session, "get",
                          side_effect=[ecva, listing]) as get:
            urls = scraper.get_paper_urls(2026)

        self.assertEqual(get.call_args_list[1].args[0],
                         "https://eccv.ecva.net/virtual/2026/papers.html")
        self.assertEqual(urls, ["https://eccv.ecva.net/virtual/2026/poster/4784"])

    def test_eccv_2026_falls_back_when_ecva_is_unreachable(self):
        scraper = ECCVScraper()
        virtual = Mock(content=(
            b'<a href="/virtual/2026/poster/4784">Paper</a>'))
        with patch.object(scraper.session, "get",
                          side_effect=[None, virtual]) as get:
            urls = scraper.get_paper_urls(2026)
        self.assertEqual(get.call_count, 2)
        self.assertEqual(urls, ["https://eccv.ecva.net/virtual/2026/poster/4784"])

    def test_acl_anthology_never_selects_findings_tracks(self):
        with patch("scrapers.acl_anthology.create_gemini_model",
                   return_value=None):
            scraper = ACLAnthologyScraper("emnlp")
        main_track = "proceedings of the 2025 conference on empirical methods"
        industry = main_track + ": industry track"
        findings = ("findings of the association for computational "
                    "linguistics: emnlp 2025")
        with tempfile.TemporaryDirectory() as tmp:
            scraper._cache_path = Path(tmp) / "emnlp_tracks.json"
            scraper._cache_path.write_text(json.dumps({"2025": {"tracks": [
                {"name": main_track, "is_full_regular": True},
                {"name": industry, "is_full_regular": True},
                {"name": findings, "is_full_regular": True},
            ]}}))
            tracks = scraper._get_relevant_tracks(
                2025, [main_track, industry, findings])
        self.assertEqual(tracks, [main_track, industry])

    def test_acl_anthology_paper_text_keeps_spaces_and_new_abstract_markup(self):
        # Structure of a current aclanthology.org paper page (2026-12):
        # acl-fixed-case spans inside the title, abstract paragraphs in a
        # div instead of the older <span>.
        html = b"""<h2 id=title><a href=https://aclanthology.org/x.pdf>
          Language Varieties of <span class=acl-fixed-case>I</span>taly and
          <span class=acl-fixed-case>A</span>mbi<span class=acl-fixed-case>FC</span>
          </a></h2>
          <p class=lead><a href=/people/a/>Ada
            Lovelace</a>, <a href=/people/b/>Alan Turing</a></p>
          <div class=card-body><h5 class=card-title>Abstract</h5><div
          class=acl-markup-paragraphs><p>We study <i>BERT</i> on
          <span class=acl-fixed-case>I</span>talian.</p><p>Second
          paragraph.</p></div></div>"""
        soup = BeautifulSoup(html, "html.parser")
        with patch("scrapers.acl_anthology.create_gemini_model",
                   return_value=None):
            scraper = ACLAnthologyScraper("acl")

        self.assertEqual(scraper._extract_title(soup),
                         "Language Varieties of Italy and AmbiFC")
        self.assertEqual(scraper._extract_authors(soup),
                         ["Ada Lovelace", "Alan Turing"])
        self.assertEqual(scraper._extract_abstract(soup),
                         "We study BERT on Italian. Second paragraph.")

    def test_acl_anthology_abstract_still_reads_legacy_span_markup(self):
        html = b"""<h5 class=card-title>Abstract</h5><span>An older
          <span class=acl-fixed-case>BERT</span> abstract.</span>"""
        soup = BeautifulSoup(html, "html.parser")
        with patch("scrapers.acl_anthology.create_gemini_model",
                   return_value=None):
            scraper = ACLAnthologyScraper("acl")

        self.assertEqual(scraper._extract_abstract(soup),
                         "An older BERT abstract.")

    def test_eccv_virtual_poster_parser_uses_ecva_submission_id(self):
        html = '''<h1 class="event-title">A Useful Paper</h1>
          <div class="event-organizers">Ada Lovelace ⋅ Alan Turing</div>
          <div id="abstractText"><div><p>Useful abstract.</p></div></div>
          <a class="action-btn" target="_blank"
             href="https://media.eventhosts.cc/Conferences/ECCV2026/pdfs/7443.pdf">
            <i class="fas fa-file-pdf"></i> Paper PDF</a>'''.encode()

        paper = ECCVScraper._parse_virtual_poster_html(
            html, "https://eccv.ecva.net/virtual/2026/poster/4784")

        self.assertEqual(paper["id"], "7443_ECCV_2026_paper")
        self.assertEqual(paper["authors"], ["Ada Lovelace", "Alan Turing"])
        self.assertEqual(paper["abstract"], "Useful abstract.")
        self.assertEqual(paper["publication_status"], "archival")
        self.assertEqual(
            paper["pdf_url"],
            "https://media.eventhosts.cc/Conferences/ECCV2026/pdfs/7443.pdf")

    def test_eccv_pdf_override_replaces_broken_source_pdf(self):
        scraper = ECCVScraper()
        html = b'''<h1 class="event-title">LineGraph2Road</h1>
          <div class="event-organizers">Zhengyang Wei</div>
          <a href="https://media.eventhosts.cc/Conferences/ECCV2026/pdfs/7104.pdf">
            Paper PDF</a>'''
        with patch.object(scraper.session, "get",
                          return_value=Mock(content=html)):
            paper = scraper.parse_paper(
                "https://eccv.ecva.net/virtual/2026/poster/4703")
        self.assertEqual(paper["id"], "7104_ECCV_2026_paper")
        self.assertEqual(paper["pdf_url"], "https://arxiv.org/pdf/2602.23290v2")

        # A resumed record is not re-parsed; the download still uses the
        # override.
        stored = {"id": "7104_ECCV_2026_paper", "title": "LineGraph2Road",
                  "pdf_url": "https://media.eventhosts.cc/Conferences/"
                             "ECCV2026/pdfs/7104.pdf"}
        with tempfile.TemporaryDirectory() as temp_dir, \
                patch("scrapers.base.PAPERS_DIR", Path(temp_dir)), \
                patch.object(scraper.session, "download_file",
                             return_value=True) as download:
            self.assertTrue(scraper.download_pdf(stored, 2026))
        self.assertEqual(download.call_args.args[0],
                         "https://arxiv.org/pdf/2602.23290v2")
        self.assertEqual(stored["pdf_url"], "https://arxiv.org/pdf/2602.23290v2")

    def test_eccv_virtual_poster_without_pdf_is_rejected(self):
        html = b'<h1 class="event-title">A Useful Paper</h1>'
        self.assertIsNone(ECCVScraper._parse_virtual_poster_html(
            html, "https://eccv.ecva.net/virtual/2026/poster/4784"))

    def test_eccv_ecva_record_is_archival(self):
        scraper = ECCVScraper()
        page = Mock(content=b'''<div id="papertitle">A Useful Paper</div>
          <div id="authors"><i>Ada Lovelace*</i></div>
          <div id="abstract">Useful abstract.</div>
          <a href="../papers/07443.pdf">pdf</a>''')
        url = ("https://www.ecva.net/papers/eccv_2026/papers_ECCV/html/"
               "7443_ECCV_2026_paper.php")

        with patch.object(scraper.session, "get", return_value=page):
            paper = scraper.parse_paper(url)

        self.assertEqual(paper["id"], "7443_ECCV_2026_paper")
        self.assertEqual(paper["metadata_source"], "ecva")
        self.assertEqual(paper["publication_status"], "archival")

    def test_eccv_doi_link_with_space_keeps_chapter_suffix(self):
        # ECVA's 2022 pages for LNCS 13694/13697 write the chapter link as
        # ".../978-3-031-19830-4 _1"; stopping at the space yields the
        # proceedings-volume DOI shared by every paper in the volume.
        soup = BeautifulSoup(
            '<a href="https://link.springer.com/chapter/'
            '10.1007/978-3-031-19830-4 _1">DOI</a>', "html.parser")

        self.assertEqual(ECCVScraper()._extract_doi(soup),
                         "10.1007/978-3-031-19830-4_1")

    def test_eccv_doi_override_replaces_wrong_source_doi(self):
        # ECVA links 4746 (Customize-A-Video) to 4743's (SMILe) chapter DOI.
        scraper = ECCVScraper()
        page = Mock(content=b'''<div id="papertitle">Customize-A-Video</div>
          <a href="../papers/04746.pdf">pdf</a>
          <a href="https://link.springer.com/chapter/10.1007/978-3-031-73411-3_20">DOI</a>''')
        crossref = Mock(text="@inbook{x, DOI={10.1007/978-3-031-73024-5_20}}")
        url = ("https://www.ecva.net/papers/eccv_2024/papers_ECCV/html/"
               "4746_ECCV_2024_paper.php")

        with patch.object(scraper.session, "get",
                          side_effect=[page, crossref]) as get:
            paper = scraper.parse_paper(url)

        self.assertEqual(get.call_args_list[1].args[0],
                         "https://doi.org/10.1007/978-3-031-73024-5_20")
        self.assertEqual(paper["bibtex_extra"]["doi"],
                         "10.1007/978-3-031-73024-5_20")

    def test_uai_legacy_url_is_the_papers_own_pdf(self):
        rows = {
            2015: '''<table><tr><td><a href="proceedings/papers/9.pdf">pdf</a>
                     <b>ID: 9</b></td><td><div><b>Bethe Approximations</b>
                     <i>Adrian Weller, Cambridge</i></div></td></tr></table>''',
            2017: '''<table><tr><td><a href='http://auai.org/uai2017/proceedings/papers/65.pdf'>pdf</a></td>
                     <td><h5>ID: 65</h5><h4>A Fast Eigensolver</h4>Ada Lovelace</td></tr></table>''',
        }
        expected = {
            2015: "https://www.auai.org/uai2015/proceedings/papers/9.pdf",
            2017: "https://www.auai.org/uai2017/proceedings/papers/65.pdf",
        }
        scraper = UAIScraper()
        for year, html in rows.items():
            with self.subTest(year=year):
                soup = BeautifulSoup(html, "html.parser")
                [paper] = scraper._legacy_extract_all_papers(
                    soup, year, "https://www.auai.org/listing")
                self.assertEqual(paper["url"], expected[year])

    def test_parallel_pdf_retry_checkpoints_distinct_papers(self):
        class RetryScraper:
            PDF_DOWNLOAD_WORKERS = 2
            CHECKPOINT_INTERVAL = 100
            conference = "test"

            @staticmethod
            def _has_valid_local_pdf(paper):
                return False

            def download_pdf(self, paper, year):
                time.sleep(0.001)
                paper["pdf_path"] = f"papers/test/{year}/{paper['id']}.pdf"
                return True

        papers = [
            {"id": str(index), "pdf_url": f"https://x/{index}.pdf"}
            for index in range(10)
        ]

        completed = BaseScraper._retry_missing_pdfs(RetryScraper(), papers, 2026)

        self.assertEqual(completed, 10)
        self.assertTrue(all(paper.get("pdf_path") for paper in papers))

    def test_download_file_overwrite_replaces_valid_existing_pdf(self):
        from utils import RobustSession
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "p.pdf"
            old = b"%PDF-1.7 provisional" + b"x" * 2048 + b"\n%%EOF\n"
            new = b"%PDF-1.7 camera-ready" + b"y" * 2048 + b"\n%%EOF\n"
            path.write_bytes(old)
            session = RobustSession(delay=0)
            response = Mock(headers={},
                            iter_content=Mock(return_value=[new]))
            with patch.object(session, "get", return_value=response) as get:
                self.assertTrue(session.download_file("https://x/p.pdf", path))
                get.assert_not_called()
                self.assertEqual(path.read_bytes(), old)

                self.assertTrue(session.download_file(
                    "https://x/p.pdf", path, overwrite=True))
            self.assertEqual(path.read_bytes(), new)
            self.assertFalse(path.with_name("p.pdf.part").exists())

    def test_truncated_download_is_rejected_and_keeps_existing_pdf(self):
        from utils import RobustSession
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "p.pdf"
            old = b"%PDF-1.7 provisional" + b"x" * 2048 + b"\n%%EOF\n"
            path.write_bytes(old)
            truncated = b"%PDF-1.7 camera-ready" + b"y" * 4096
            session = RobustSession(delay=0)
            response = Mock(headers={},
                            iter_content=Mock(return_value=[truncated]))
            with patch.object(session, "get", return_value=response):
                self.assertFalse(session.download_file(
                    "https://x/p.pdf", path, overwrite=True))
            self.assertEqual(path.read_bytes(), old)
            self.assertFalse(path.with_name("p.pdf.part").exists())

            new_path = Path(temp_dir) / "new.pdf"
            with patch.object(session, "get", return_value=response):
                self.assertFalse(session.download_file(
                    "https://x/new.pdf", new_path))
            self.assertFalse(new_path.exists())

    def test_invalid_existing_pdf_is_replaced_by_valid_download(self):
        from utils import RobustSession
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "p.pdf"
            path.write_bytes(b"%PDF-1.7 truncated" + b"x" * 4096)
            new = b"%PDF-1.7 camera-ready" + b"y" * 2048 + b"\n%%EOF\n"
            session = RobustSession(delay=0)
            response = Mock(headers={}, iter_content=Mock(return_value=[new]))
            with patch.object(session, "get", return_value=response) as get:
                self.assertTrue(session.download_file("https://x/p.pdf", path))
            get.assert_called_once()
            self.assertEqual(path.read_bytes(), new)

    def test_failed_overwrite_keeps_existing_pdf(self):
        from utils import RobustSession
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "p.pdf"
            old = b"%PDF-1.7 provisional" + b"x" * 2048 + b"\n%%EOF\n"
            path.write_bytes(old)
            session = RobustSession(delay=0)
            response = Mock(headers={}, iter_content=Mock(
                side_effect=ConnectionError("reset")))
            with patch.object(session, "get", return_value=response):
                self.assertFalse(session.download_file(
                    "https://x/p.pdf", path, overwrite=True))
            self.assertEqual(path.read_bytes(), old)
            self.assertFalse(path.with_name("p.pdf.part").exists())

    def test_local_pdf_check_rejects_html_with_pdf_extension(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            path = root / "papers/icml/2026/p.pdf"
            path.parent.mkdir(parents=True)
            path.write_bytes(b"<html>challenge</html>" + b"x" * 2048)
            paper = {"pdf_path": "papers/icml/2026/p.pdf"}
            with patch("scrapers.base.DATA_ROOT", root):
                self.assertFalse(BaseScraper._has_valid_local_pdf(paper))
            path.write_bytes(b"%PDF-1.7\n" + b"x" * 2048 + b"\n%%EOF\n")
            with patch("scrapers.base.DATA_ROOT", root):
                self.assertTrue(BaseScraper._has_valid_local_pdf(paper))
            path.write_bytes(b"%PDF-1.7\n" + b"x" * 2048)
            with patch("scrapers.base.DATA_ROOT", root):
                self.assertFalse(BaseScraper._has_valid_local_pdf(paper))

    def test_pdf_file_problem_requires_trailing_eof_marker(self):
        from utils import PDF_EOF_WINDOW, pdf_file_problem
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "p.pdf"
            path.write_bytes(b"%PDF-1.6\n" + b"x" * 2048 + b"\n%%EOF\n" +
                             b" " * 512)
            self.assertIsNone(pdf_file_problem(path, min_size=1024))
            # A truncated incremental update: an earlier section's %%EOF
            # survives, but not in the trailing window.
            path.write_bytes(b"%PDF-1.6\n%%EOF\n" +
                             b"x" * (PDF_EOF_WINDOW + 100))
            self.assertEqual(pdf_file_problem(path), "missing_eof")
            path.write_bytes(b"<html>%%EOF</html>")
            self.assertEqual(pdf_file_problem(path), "invalid_signature")
            self.assertEqual(pdf_file_problem(path, min_size=1024), "undersized")


class NewVenueParserTests(unittest.TestCase):
    def test_aamas_contents_keeps_main_track_and_derives_pages(self):
        html = """
          <p><strong><a name="KT"></a>Keynote Talks</strong></p>
          <p><a href="../pdfs/p1.pdf">A Keynote</a>&nbsp;<font>(Page
            1)</font><font><br>Ann Speaker<i> (Somewhere)</i></font></p>
          <p><strong><a name="FP"></a>Full Research Papers</strong></p>
          <p><a href="../pdfs/p4.pdf">A Useful
            Paper</a>&nbsp;<font>(Page 4)</font><font><br>
            Ada Lovelace <i>(Analytical Engines)</i><br>Alan
            Turing <i>(Bletchley)</i></font></p>
          <p><strong><a name="EA"></a>Extended Abstracts</strong></p>
          <p><a href="../pdfs/p13.pdf">A Short Paper</a>&nbsp;<font>(Page
            13)</font><font><br>Grace Hopper <i>(Navy)</i></font></p>
          <p><a href="../docs/welcome.pdf">Welcome</a></p>""".encode()

        papers = AAMASScraper._parse_contents(
            html, 2024,
            "https://www.ifaamas.org/Proceedings/aamas2024/forms/contents.htm")

        self.assertEqual([p["id"] for p in papers], ["p4"])
        paper = papers[0]
        self.assertEqual(paper["title"], "A Useful Paper")
        self.assertEqual(paper["authors"], ["Ada Lovelace", "Alan Turing"])
        self.assertEqual(paper["track"], "Full Research Papers")
        self.assertEqual(paper["bibtex_extra"]["pages"], "4--12")
        self.assertIn("23rd International Conference",
                      paper["bibtex_extra"]["booktitle"])
        self.assertEqual(
            paper["pdf_url"],
            "https://www.ifaamas.org/Proceedings/aamas2024/pdfs/p4.pdf")

    def test_ecai_listing_uses_section_dividers_and_page_floor(self):
        def item(title, authors, pages, article_id):
            authors_div = (f'<div class="value authors">{authors}</div>'
                           if authors else "")
            return (f'<div class="bookseriesvolumearticlelistitem">'
                    f'<div class="value title"><a href="/volumearticle/{article_id}">'
                    f'{title}</a></div>{authors_div}'
                    f'<div class="value pages">{pages}</div>'
                    f'<form><input name="id" value="{article_id}"/></form></div>')
        html = "".join([
            item("Front Matter", "", "i - x", 1),
            item("Main Track Papers", "", "1", 2),
            item("A Useful Paper", "Ada Lovelace, Alan Turing", "3 - 10", 3),
            item("Too Short", "Grace Hopper", "11 - 12", 4),
            item("Demo Track", "", "13", 5),
            item("A Demo", "Ada Lovelace", "14 - 21", 6),
            # ECAI 2012 names its invited-paper section this way.
            item("Frontiers of Artificial Intelligence", "", "22", 7),
            item("An Invited Paper", "Alan Turing", "23 - 28", 8),
        ]).encode()

        papers = ECAIScraper._select_main_track(ECAIScraper._parse_listing(html))

        self.assertEqual([p["title"] for p in papers], ["A Useful Paper"])
        self.assertEqual(papers[0]["authors"], ["Ada Lovelace", "Alan Turing"])
        self.assertEqual(papers[0]["url"],
                         "https://ebooks.iospress.nl/volumearticle/3")

    def test_ecai_article_and_post_pdf_download(self):
        html = b"""<meta name="citation_doi" content="10.3233/FAIA250778">
          <meta name="citation_firstpage" content="3">
          <meta name="citation_lastpage" content="10">
          <div class="abstract">Abstract Useful abstract.</div>
          <span class="metadata_label">Ebook</span>
          <div class="value">Volume 413: ECAI 2025</div>"""
        listed = {"title": "A Useful Paper", "authors": ["Ada Lovelace"],
                  "article_id": "3", "track": "Machine Learning"}

        paper = ECAIScraper._parse_article(html, listed)

        self.assertEqual(paper["id"], "FAIA250778")
        self.assertEqual(paper["abstract"], "Useful abstract.")
        self.assertEqual(paper["bibtex_extra"]["pages"], "3--10")
        self.assertEqual(paper["bibtex_extra"]["volume"], "413")

        scraper = ECAIScraper()
        with patch.object(scraper.session, "download_file",
                          return_value=True) as download:
            self.assertTrue(scraper.download_pdf(paper, 2025))
        self.assertEqual(download.call_args.kwargs["method"], "POST")
        self.assertEqual(download.call_args.kwargs["data"], {"id": "3"})

    def test_ecai_pdf_retry_opens_article_page_for_session_cookie(self):
        # IOS Press answers the PDF POST with 503 unless the session holds
        # the cookie set by the article page. A resumed scrape retries
        # missing PDFs before parsing any page, so download_pdf must fetch
        # the article page itself when the cookie is missing.
        paper = {"id": "FAIA250778", "title": "A Useful Paper",
                 "article_id": "3",
                 "url": "https://ebooks.iospress.nl/volumearticle/3"}
        scraper = ECAIScraper()
        events = []

        def fake_get(url, **kwargs):
            events.append(("get", url))
            scraper.session.session.cookies.set(
                "ASP.NET_SessionId", "x", domain="ebooks.iospress.nl")
            return Mock()

        def fake_download(url, path, **kwargs):
            events.append(("post", url))
            return True

        with patch.object(scraper.session, "get", side_effect=fake_get), \
                patch.object(scraper.session, "download_file",
                             side_effect=fake_download):
            self.assertTrue(scraper.download_pdf(paper, 2025))
            self.assertTrue(scraper.download_pdf(paper, 2025))

        self.assertEqual(events, [
            ("get", "https://ebooks.iospress.nl/volumearticle/3"),
            ("post", "https://ebooks.iospress.nl/Download/Pdf"),
            ("post", "https://ebooks.iospress.nl/Download/Pdf"),
        ])

    def test_tacl_volume_excludes_front_matter_by_id(self):
        html = b"""<strong><a class=align-middle href=/Q13-1000/>Front</a></strong>
          <strong><a class=align-middle href=/Q13-1001/>Paper One</a></strong>
          <strong><a class=align-middle href=/2024.tacl-1.0/>Front</a></strong>
          <strong><a class=align-middle href=/2024.tacl-1.1/>Paper Two</a></strong>
          <strong><a class=align-middle href=/people/x/>Not a paper</a></strong>"""

        urls = TACLScraper()._extract_paper_urls(html)

        self.assertEqual(urls, ["https://aclanthology.org/Q13-1001/",
                                "https://aclanthology.org/2024.tacl-1.1/"])

    def test_colm_accepted_list_is_provisional_and_keyed_by_openreview(self):
        html = b"""<p><span>Award</span> <a href="https://openreview.net/forum?id=qQb1JLrwol">
          A Useful Paper</a> <br/> <em>Ada Lovelace, Alan Turing</em></p>"""

        papers = COLMScraper._parse_accepted_list(html)

        self.assertEqual(len(papers), 1)
        self.assertEqual(papers[0]["id"], "qQb1JLrwol")
        self.assertEqual(papers[0]["authors"], ["Ada Lovelace", "Alan Turing"])
        self.assertEqual(papers[0]["source_ids"], {"openreview": "qQb1JLrwol"})
        self.assertEqual(papers[0]["publication_status"], "provisional")

    def test_colm_openreview_notes_are_archival(self):
        scraper = COLMScraper()
        note = {"id": "abc", "content": {
            "title": {"value": "A Useful Paper"},
            "authors": {"value": ["Ada Lovelace"]},
            "abstract": {"value": "Useful abstract."},
            "pdf": {"value": "/pdf/abc.pdf"},
            "venueid": {"value": "colmweb.org/COLM/2025/Conference"}}}

        with patch.object(scraper._openreview, "get_notes",
                          return_value=[note]) as get_notes:
            urls = scraper.get_paper_urls(2025)

        get_notes.assert_called_once_with(
            "colmweb.org/COLM/2025/Conference/-/Submission",
            "colmweb.org/COLM/2025/Conference")
        paper = scraper.parse_paper(urls[0])
        self.assertEqual(paper["publication_status"], "archival")
        self.assertEqual(paper["pdf_url"], "https://openreview.net/pdf/abc.pdf")

    @staticmethod
    def _tmlr_note(note_id, pdate, **content):
        note = {"id": note_id, "content": {
            "title": {"value": f"Paper {note_id}"},
            "authors": {"value": ["Ada Lovelace"]},
            "abstract": {"value": "Useful abstract."},
            "pdf": {"value": f"/pdf/{note_id}.pdf"},
            "venue": {"value": "Accepted by TMLR"},
            "venueid": {"value": "TMLR"},
            **{key: {"value": value} for key, value in content.items()}}}
        if pdate is not None:
            note["pdate"] = pdate
        return note

    def test_tmlr_year_is_the_utc_publication_year(self):
        scraper = TMLRScraper()
        notes = [
            self._tmlr_note("last2024", 1735689599000),   # 2024-12-31T23:59:59Z
            self._tmlr_note("first2025", 1735689600000,   # 2025-01-01T00:00:00Z
                            certifications=["Survey Certification"]),
            self._tmlr_note("undated", None),
        ]
        with patch.object(scraper._openreview, "get_notes",
                          return_value=notes) as get_notes:
            with self.assertLogs("scrapers.tmlr", "WARNING") as logs:
                urls = scraper.get_paper_urls(2025)

        get_notes.assert_called_once_with("TMLR/-/Submission", "TMLR")
        self.assertEqual(urls, ["https://openreview.net/forum?id=first2025"])
        self.assertIn("undated", logs.output[0])
        paper = scraper.parse_paper(urls[0])
        self.assertEqual(paper["publication_status"], "archival")
        self.assertEqual(paper["certifications"], ["Survey Certification"])
        self.assertEqual(paper["pdf_url"],
                         "https://openreview.net/pdf/first2025.pdf")

    def test_tmlr_openreview_failure_is_not_an_empty_year(self):
        scraper = TMLRScraper()
        with patch.object(scraper._openreview, "get_notes",
                          side_effect=RuntimeError("OpenReview API error")):
            with self.assertRaises(RuntimeError):
                scraper.get_paper_urls(2025)

    @staticmethod
    def _findings_session(pages):
        def get(url, **_kwargs):
            html = pages.get(url.removeprefix("https://aclanthology.org"))
            return SimpleNamespace(content=html.encode()) if html else None
        return get

    def test_acl_findings_collects_every_volume_of_the_year(self):
        def volume(volume_id, *numbers):
            return "".join(
                f'<strong><a class="align-middle" href="/{volume_id}.{n}/">'
                f"Paper {n}</a></strong>" for n in numbers)
        pages = {
            "/venues/findings/": "".join(
                f'<a class="align-middle" href="/volumes/{v}/">{title}</a>'
                for v, title in (
                    ("2025.findings-acl", "Findings: ACL 2025"),
                    # Listed under the main conference's title.
                    ("2025.findings-ijcnlp", "Proceedings of the 14th IJCNLP"),
                    ("2024.findings-acl", "Findings: ACL 2024"),
                    ("2025.acl-long", "ACL 2025"))),
            "/volumes/2025.findings-acl/":
                volume("2025.findings-acl", 0, 1, 10)
                + volume("2025.acl-long", 7),
            "/volumes/2025.findings-ijcnlp/":
                volume("2025.findings-ijcnlp", 1),
        }
        scraper = ACLFindingsScraper()
        with patch.object(scraper.session, "get",
                          side_effect=self._findings_session(pages)):
            self.assertEqual(scraper.get_paper_urls(2025), [
                "https://aclanthology.org/2025.findings-acl.1/",
                "https://aclanthology.org/2025.findings-acl.10/",
                "https://aclanthology.org/2025.findings-ijcnlp.1/"])
            self.assertEqual(scraper.get_paper_urls(2019), [])

    def test_acl_findings_unreadable_volume_stops_the_year(self):
        pages = {"/venues/findings/":
                 '<a href="/volumes/2025.findings-acl/">Findings</a>'}
        for body in (None, "<p>No papers here</p>"):
            pages["/volumes/2025.findings-acl/"] = body
            scraper = ACLFindingsScraper()
            with patch.object(scraper.session, "get",
                              side_effect=self._findings_session(pages)):
                with self.assertRaises(RuntimeError):
                    scraper.get_paper_urls(2025)

    def test_cvpr_findings_reads_only_its_own_listing(self):
        def entry(path):
            return f'<dt class="ptitle"><br/><a href="{path}">Title</a></dt>'
        paper = "/content/CVPR2026F/html/A_Paper_CVPRF_2026_paper.html"
        pages = [
            entry(paper) + entry(paper)
            + entry("/content/CVPR2026/html/B_CVPR_2026_paper.html"),
            None, "<p>No papers here</p>"]
        responses = [SimpleNamespace(content=p.encode()) if p else None
                     for p in pages]
        scraper = CVPRFindingsScraper()
        self.assertEqual(scraper.conference, "cvprfindings")
        with patch.object(scraper.session, "get",
                          side_effect=responses) as get:
            self.assertEqual(scraper.get_paper_urls(2026),
                             ["https://openaccess.thecvf.com" + paper])
            get.assert_called_with(
                "https://openaccess.thecvf.com/CVPR2026_findings?day=all")
            for _ in range(2):
                with self.assertRaises(RuntimeError):
                    scraper.get_paper_urls(2026)

    def test_new_venues_have_bibtex_templates(self):
        for conf in ("tacl", "tmlr", "aclfindings", "cvprfindings", "eacl",
                     "coling", "colm", "corl", "aamas", "ecai"):
            paper = {"id": "x", "title": "A Useful Paper",
                     "authors": ["Ada Lovelace"], "year": 2025, "conference": conf}
            assign_bibtex([paper])
            self.assertIn("bibtex", paper, conf)
        self.assertTrue(paper["bibtex"].startswith("@inproceedings{"))


class MonitorTests(unittest.TestCase):
    def test_registry_is_valid(self):
        entries = load_registry(
            Path(__file__).resolve().parents[1] /
            "automation" / "conferences.json")
        self.assertEqual(
            {(entry["venue"], entry["year"]) for entry in entries},
            {
                ("icml", 2026), ("aistats", 2026), ("ijcai", 2026),
                ("iclr", 2026), ("neurips", 2026), ("colt", 2026),
                ("uai", 2026), ("cvpr", 2026), ("iccv", 2027),
                ("eccv", 2026), ("aaai", 2026), ("jmlr", 2026),
                ("acl", 2026), ("emnlp", 2026), ("naacl", 2027),
                ("tacl", 2026), ("tmlr", 2026), ("aclfindings", 2026),
                ("cvprfindings", 2026),
                ("eacl", 2026), ("coling", 2026),
                ("colm", 2026), ("corl", 2026), ("aamas", 2026),
                ("ecai", 2026),
            })

    def test_official_html_soup_contains_isolates_year(self):
        # Regression coverage for the ":-soup-contains()" pattern used to
        # target one year's entry inside a multi-year listing page (e.g.
        # ECCV's papers.php, AAAI's OJS issue archive) without matching
        # older years also present on the same page.
        source = {
            "type": "official_html",
            "url": "https://example.invalid/papers.php",
            "item_selector": 'button.accordion:-soup-contains("ECCV 2026")',
            "minimum_count": 1,
        }
        session = Mock()
        monitor = Monitor(session=session)

        session.get.return_value = Mock(content=(
            b'<button class="accordion">ECCV 2024 Papers</button>'
            b'<button class="accordion">ECCV 2022 Papers</button>'
        ))
        status, count, _, _ = monitor.check("eccv", 2026, source)
        self.assertEqual((status, count), ("unavailable", 0))

        session.get.return_value = Mock(content=(
            b'<button class="accordion">ECCV 2026 Papers</button>'
            b'<button class="accordion">ECCV 2024 Papers</button>'
        ))
        status, count, _, _ = monitor.check("eccv", 2026, source)
        self.assertEqual((status, count), ("available", 1))

    def test_state_is_separate_and_upserted(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = StateStore(Path(temp_dir) / "state.sqlite3")
            event = {
                "venue": "icml", "year": 2026, "source_key": "test:x",
                "checked_at": "2026-01-01T00:00:00+00:00",
                "status": "available", "content_hash": "abc",
                "item_count": 3, "detail": "",
                "snapshot_path": "/tmp/first.json",
            }
            store.put(event)
            event.update(content_hash="def", item_count=4)
            store.put(event)

            state = store.get("icml", 2026, "test:x")

        self.assertEqual(state["content_hash"], "def")
        self.assertEqual(state["item_count"], 4)
        self.assertEqual(state["snapshot_path"], "/tmp/first.json")

    def test_snapshot_is_content_addressed(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            state = Path(temp_dir) / "state.sqlite3"
            event = {
                "venue": "ijcai", "year": 2026, "content_hash": "abc123",
            }
            first = save_snapshot(state, event, "official_html", b"first", ".html")
            second = save_snapshot(state, event, "official_html", b"second", ".html")

            self.assertNotEqual(first, second)
            self.assertEqual(Path(first).read_bytes(), b"first")
            self.assertEqual(Path(second).read_bytes(), b"second")


def track_classifier(venue, tracks):
    """A TrackClassifier whose Gemini answers with ``tracks``."""
    model = Mock()
    model.generate_content.return_value = Mock(
        text=json.dumps({"tracks": tracks}))
    return TrackClassifier(venue, lambda prompt: model)


class TrackPolicyTests(unittest.TestCase):
    def decisions(self, venue, *names):
        classifier = TrackClassifier(venue, lambda prompt: self.fail("asked"))
        return [e["decision"] for e in classifier.decide("test", list(names))]

    def test_recorded_decisions_never_reach_the_model(self):
        self.assertEqual(self.decisions(
            "ijcai", "main track", "survey track", "AI for Good", "ai4tech: x",
            "journal track", "best sister conferences", "demo track"),
            ["include"] * 4 + ["exclude"] * 3)
        annual = ("proceedings of the 63rd annual meeting of the association "
                  "for computational linguistics (volume {})")
        self.assertEqual(self.decisions(
            "acl", annual.format("1: long papers"),
            annual.format("6: industry track"),
            annual.format("3: system demonstrations"),
            annual.format("4: student research workshop"),
            "findings of the association for computational linguistics: acl 2025",
            "proceedings of the 2nd workshop on x (volume 1: long papers)"),
            ["include"] * 2 + ["exclude"] + ["separate"] * 3)
        self.assertEqual(self.decisions(
            "acl", "proceedings of the acl interactive poster and "
            "demonstration sessions"), ["include"])
        self.assertEqual(self.decisions(
            "coling", "international conference on computational linguistics "
            "coling 1969: index to preprints"), ["exclude"])
        # A joint edition is filed once.
        joint = ("proceedings of the 21st international conference on "
                 "computational linguistics and 44th annual meeting of the "
                 "association for computational linguistics")
        self.assertEqual(self.decisions("coling", joint), ["separate"])
        self.assertEqual(self.decisions(
            "aaai", "AAAI Technical Track on  Machine Learning II",
            "IAAI Technical Track on Emerging Applications of AI",
            "AAAI Student Abstract and Poster Program"),
            ["include", "separate", "exclude"])

    def test_uncertain_track_stops_the_year_and_caches_nothing(self):
        scraper = ACLAnthologyScraper("emnlp")
        scraper.classifier = track_classifier("emnlp", [
            {"name": "a new kind of volume", "decision": "uncertain",
             "reason": "name says nothing"}])
        with tempfile.TemporaryDirectory() as tmp:
            scraper._cache_path = Path(tmp) / "emnlp_tracks.json"
            with self.assertRaisesRegex(UndecidedTracksError,
                                        "a new kind of volume"):
                scraper._get_relevant_tracks(2027, ["a new kind of volume"])
            self.assertFalse(scraper._cache_path.exists())

    def test_failed_or_invalid_answers_are_not_turned_into_exclusions(self):
        failing = Mock()
        failing.generate_content.side_effect = OSError("offline")
        classifiers = [
            TrackClassifier("ijcai", lambda prompt: None),
            TrackClassifier("ijcai", lambda prompt: failing),
            track_classifier("ijcai", []),
            track_classifier("ijcai", [{"name": "new", "decision": "no"}]),
        ]
        for classifier in classifiers:
            with self.subTest(), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "t.json"
                scraper = IJCAIScraper()
                scraper.classifier = classifier
                with patch("scrapers.ijcai._LABELED_PATH", path), \
                        self.assertRaises(RuntimeError):
                    scraper._get_relevant_tracks(2027, ["main track", "new"])
                self.assertFalse(path.exists())

    def test_track_missing_from_a_cached_year_is_judged(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.json"
            path.write_text(json.dumps({"2026": {"tracks": [
                {"name": "main track", "is_full_regular": True},
                {"name": "survey track", "is_full_regular": False}]}}))
            scraper = IJCAIScraper()
            scraper.classifier = track_classifier("ijcai", [
                {"name": "New Track", "decision": "include", "reason": "full"},
            ])
            with patch("scrapers.ijcai._LABELED_PATH", path):
                tracks = scraper._get_relevant_tracks(
                    2026, ["main track", "survey track", "new track"])
            saved = json.loads(path.read_text())["2026"]["tracks"]
        # The cached label of an earlier year is kept as it was.
        self.assertEqual(tracks, ["main track", "new track"])
        self.assertEqual(saved[2]["decided_by"], "model")
        self.assertEqual(saved[2]["reason"], "full")


class AAAIIssueTests(unittest.TestCase):
    ISSUE_URL = "https://ojs.aaai.org/index.php/AAAI/issue/view/554"
    ISSUE_PAGE = (
        b'<div class="sections"><div class="section">'
        b"<h2>AAAI Technical Track on  Machine Learning II</h2><ul><li>"
        b'<h3 class="title"><a href="https://ojs.aaai.org/index.php/AAAI/'
        b'article/view/26074">T</a></h3></li></ul></div></div>')
    CHALLENGE = (b'<title>Making sure you&#39;re not a bot!</title>'
                 b'<link href="/.within.website/x/xess/xess.min.css">')

    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.cache = Path(temp_dir.name)
        for name in ("pages", "tracks"):
            patcher = patch(f"scrapers.aaai._{name.upper()}_CACHE",
                            self.cache / f"aaai_{name}.json")
            patcher.start()
            self.addCleanup(patcher.stop)
        with patch("scrapers.aaai.create_gemini_model", return_value=None):
            self.scraper = AAAIScraper()
        self.scraper.session = Mock()

    def collect(self):
        issues = [{"title": "AAAI-23 Technical Tracks 7", "url": self.ISSUE_URL,
                   "series": "Vol. 37 No. 7"}]
        with patch.object(self.scraper, "_get_issues_for_year", return_value=issues):
            return self.scraper.get_paper_urls(2023)

    def test_bibtex_fields_come_from_the_article_page(self):
        def extra(*tags):
            return self.scraper._extract_bibtex_extra(BeautifulSoup("".join(
                f'<meta name="citation_{k}" content="{v}"/>' for k, v in tags),
                "html.parser"))
        ids = (("volume", "37"), ("issue", "7"), ("doi", "10.1609/aaai.v37i7.26074"))
        base = {"volume": "37", "number": "7", "doi": "10.1609/aaai.v37i7.26074"}
        self.assertEqual(
            extra(*ids, ("firstpage", "8940"), ("lastpage", "8948")),
            {**base, "pages": "8940–8948"})
        self.assertEqual(extra(*ids), base)

    def test_section_label_matches_despite_whitespace(self):
        self.scraper.session.get.return_value = Mock(content=self.ISSUE_PAGE)
        self.assertEqual(self.collect(), [
            "https://ojs.aaai.org/index.php/AAAI/article/view/26074"])

    def test_unreadable_issue_fails_and_is_not_cached(self):
        for response in (None, Mock(content=self.CHALLENGE), Mock(content=b"")):
            with self.subTest(response=response):
                self.scraper.session.get.return_value = response
                with self.assertRaisesRegex(RuntimeError, "Vol. 37 No. 7"):
                    self.collect()
                self.assertFalse((self.cache / "aaai_tracks.json").exists())

    def test_unlabelled_section_fails_and_is_not_cached(self):
        self.scraper.session.get.return_value = Mock(
            content=self.ISSUE_PAGE.replace(b"AAAI Technical Track", b"A Track"))
        self.scraper.classifier = track_classifier("aaai", [])
        with self.assertRaises(RuntimeError):
            self.collect()
        self.assertFalse((self.cache / "aaai_tracks.json").exists())

    def test_unreadable_archive_keeps_the_issue_cache(self):
        cache = self.cache / "aaai_pages.json"
        cache.write_text('{"first_issue_url": "x", "issues": []}')
        self.scraper.session.get.return_value = Mock(content=self.CHALLENGE)
        with self.assertRaises(RuntimeError):
            self.scraper.get_paper_urls(2023)
        self.assertEqual(cache.read_text(), '{"first_issue_url": "x", "issues": []}')

    def test_archive_refresh_stops_at_the_last_page(self):
        def page(number, more):
            return Mock(content=(
                '<div class="page_issue_archive"><ul class="issues_archive"><li>'
                '<div class="obj_issue_summary"><h2><a class="title" '
                f'href="u{number}">AAAI-23 Technical Tracks {number}</a>'
                f'<div class="series">Vol. 37 No. {number}</div></h2></div>'
                '</li></ul><div class="cmp_pagination">'
                + ('<a class="next" href="x">Next</a>' if more else "")
                + "</div></div>").encode())
        self.scraper.issue_model = Mock()
        self.scraper.issue_model.generate_content.return_value = Mock(
            text=json.dumps({"issues": [
                {"title": f"AAAI-23 Technical Tracks {n}", "is_main_aaai": True}
                for n in (1, 2)]}))

        self.scraper.session.get.side_effect = [page(2, True), page(1, False), None]
        with patch("scrapers.aaai.time.sleep"):
            cache = self.scraper._refresh_pages_cache({}, "u2")
            self.assertEqual([i["url"] for i in cache["issues"]], ["u2", "u1"])

            (self.cache / "aaai_pages.json").unlink()
            self.scraper.session.get.side_effect = [page(2, True), None]
            with self.assertRaises(RuntimeError):
                self.scraper._refresh_pages_cache({}, "u2")
        self.assertFalse((self.cache / "aaai_pages.json").exists())

    def test_failed_issue_labelling_is_not_defaulted(self):
        with self.assertRaises(RuntimeError):
            self.scraper._label_issues_inplace(
                [{"title": "AAAI-27 Technical Tracks 1", "inferred_year": 2027}])

    @staticmethod
    def papers(volume, *numbers):
        return [{"issue": f"Vol. {volume} No. {n}: T"} for n in numbers]

    def test_missing_issue_numbers(self):
        self.assertEqual(missing_issues(self.papers(37, 1, 2, 5), 2023),
                         [(37, 3), (37, 4)])
        self.assertEqual(missing_issues(self.papers(33, "01"), 2019), [])
        # Vol. 34 No. 8 holds IAAI papers only.
        self.assertEqual(
            missing_issues(self.papers(34, 1, 2, 3, 4, 5, 6, 7, 9), 2020), [])

    def test_cached_issue_list_reveals_a_missing_last_issue(self):
        def issue(number, main=True):
            return {"url": f"u{number}", "series": f"Vol. 40 No. {number}",
                    "inferred_year": 2026, "is_main_aaai": main}
        (self.cache / "aaai_pages.json").write_text(json.dumps(
            {"issues": [issue(1), issue(2), issue(3), issue(4, main=False)]}))
        (self.cache / "aaai_tracks.json").write_text(json.dumps(
            {"u3": {"tracks": [{"name": "IAAI", "is_regular_paper": False}]}}))
        self.assertEqual(
            missing_issues(self.papers(40, 1), 2026, self.cache), [(40, 2)])

    def test_validation_reports_missing_issues(self):
        papers = [dict(p, id=str(i), title="T", authors=["A"], year=2023,
                       conference="aaai", url="https://x", bibtex="@x{p}",
                       abstract="A")
                  for i, p in enumerate(self.papers(37, 1, 3))]
        self.assertEqual(validate(papers, self.cache, level="metadata"),
                         {"missing_issues": 1})


class IndependentValidationTests(unittest.TestCase):
    def test_count_duplicates_metadata_and_pdf_signature(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            pdf = root / "papers/icml/2026/p.pdf"
            pdf.parent.mkdir(parents=True)
            pdf.write_bytes(b"not a pdf" + b"x" * 2048)
            paper = {
                "id": "p", "title": "T", "authors": ["A"], "abstract": "A",
                "year": 2026, "conference": "icml", "url": "https://x",
                "bibtex": "@x{p}", "pdf_path": "papers/icml/2026/p.pdf",
            }

            issues = validate(
                [paper, dict(paper)], root, level="metadata",
                require_pdfs=True, expected_count=3)

        self.assertEqual(issues, {
            "duplicate_ids": 1, "invalid_pdf_signature": 2, "paper_count": 1})

    def test_truncated_pdf_is_reported(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            pdf = root / "papers/icml/2026/p.pdf"
            pdf.parent.mkdir(parents=True)
            pdf.write_bytes(b"%PDF-1.7\n" + b"x" * 2048)
            paper = {
                "id": "p", "title": "T", "authors": ["A"], "abstract": "A",
                "year": 2026, "conference": "icml", "url": "https://x",
                "bibtex": "@x{p}", "pdf_path": "papers/icml/2026/p.pdf",
            }

            issues = validate([paper], root, level="metadata", require_pdfs=True)

        self.assertEqual(issues, {"truncated_pdf": 1})

    def test_erratum_may_omit_abstract(self):
        paper = {
            "id": "p", "title": "Erratum: T", "authors": ["A"], "abstract": "",
            "year": 2026, "conference": "tacl", "url": "https://x",
            "bibtex": "@x{p}",
        }
        ordinary = dict(paper, id="q", title="T")

        issues = validate([paper, ordinary], Path("."), level="metadata")

        self.assertEqual(issues, {"missing_abstract": 1})

    def test_shared_urls_and_dois_are_reported_across_files(self):
        def paper(pid, url, doi):
            return {"id": pid, "url": url,
                    "bibtex": f"@x{{{pid},\n  doi={{{doi}}}\n}}",
                    "bibtex_extra": {"doi": doi}}

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "a").mkdir()
            (root / "b").mkdir()
            (root / "a/a_2022.json").write_text(json.dumps([
                paper("1", "https://x/list", "10.1007/978-3-031-19830-4"),
                paper("2", "https://x/list", "10.1007/978-3-031-19830-4_2"),
            ]))
            (root / "b/b_2024.json").write_text(json.dumps([
                paper("3", "https://x/3", "10.1007/978-3-031-19830-4_2"),
            ]))

            problems = find_problems(root)
            clean = check_unique_links_main(["--metadata-root", str(root / "b")])

        self.assertEqual(list(problems["shared url"]), ["https://x/list"])
        self.assertEqual(problems["shared doi"]["10.1007/978-3-031-19830-4_2"],
                         [("a_2022.json", "2"), ("b_2024.json", "3")])
        self.assertEqual(list(problems["springer book doi"]),
                         ["10.1007/978-3-031-19830-4"])
        self.assertEqual(clean, 0)


class CliTests(unittest.TestCase):
    def test_missing_year_returns_nonzero(self):
        result = subprocess.run(
            [sys.executable, "main.py", "acl"],
            cwd=Path(__file__).resolve().parents[1],
            capture_output=True, text=True, check=False)

        self.assertEqual(result.returncode, 2)
        self.assertIn("Please specify at least one year", result.stdout)


class StatisticsTests(unittest.TestCase):
    def test_year_ranges_preserve_gaps(self):
        self.assertEqual(format_years([2013, 2015, 2016, 2018]),
                         "2013, 2015–2016, 2018")

    def test_readme_coverage_uses_actual_years(self):
        rendered = render_readme_coverage({
            "colt": {2025: {}, 2026: {}},
            "naacl": {2024: {}, 2026: {}},
        })
        self.assertEqual(rendered, (
            "- **COLT** (2025–2026)\n"
            "- **NAACL** (2024, 2026)"))

    def test_readme_coverage_labels_provisional_years(self):
        rendered = render_readme_coverage({
            "icml": {
                2025: {"provisional_papers": 0},
                2026: {"provisional_papers": 1},
            },
        })
        self.assertEqual(rendered, "- **ICML** (2025; provisional: 2026)")

    def test_report_links_known_issues(self):
        row = dict.fromkeys((
            "papers", "pdfs", "missing_pdfs", "invalid_pdfs", "missing_abstract",
            "missing_authors", "missing_bibtex", "duplicate_ids"), 0)
        rendered = render({"colt": {2026: row}})
        self.assertIn("[known issues](docs/known-issues.md)",
                      rendered.split("## Coverage Summary")[0])

    def test_generated_section_replacement_requires_markers(self):
        text = "before\n<!-- S -->\nold\n<!-- E -->\nafter\n"
        self.assertEqual(
            replace_generated_section(text, "<!-- S -->", "<!-- E -->", "new"),
            "before\n<!-- S -->\nnew\n<!-- E -->\nafter\n")
        with self.assertRaises(ValueError):
            replace_generated_section("no markers", "<!-- S -->", "<!-- E -->", "new")

    def test_scan_validates_real_pdf_and_quality_fields(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            metadata = root / "metadata/acl"
            metadata.mkdir(parents=True)
            pdf = root / "papers/acl/2026/p.pdf"
            pdf.parent.mkdir(parents=True)
            pdf.write_bytes(b"%PDF-1.7\n" + b"x" * 1024 + b"\n%%EOF\n")
            (metadata / "acl_2026.json").write_text(
                '[{"id":"p","title":"T","authors":["A B"],'
                '"abstract":"A","bibtex":"@x{p}",'
                '"pdf_path":"papers/acl/2026/p.pdf"}]', encoding="utf-8")

            row = scan(root / "metadata", root)["acl"][2026]

        self.assertEqual(row["papers"], 1)
        self.assertEqual(row["pdfs"], 1)
        self.assertEqual(row["missing_pdfs"], 0)

    def test_scan_counts_truncated_pdf_as_invalid(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            metadata = root / "metadata/acl"
            metadata.mkdir(parents=True)
            pdf = root / "papers/acl/2026/p.pdf"
            pdf.parent.mkdir(parents=True)
            pdf.write_bytes(b"%PDF-1.7\n" + b"x" * 4096)
            (metadata / "acl_2026.json").write_text(
                '[{"id":"p","title":"T","authors":["A B"],'
                '"abstract":"A","bibtex":"@x{p}",'
                '"pdf_path":"papers/acl/2026/p.pdf"}]', encoding="utf-8")

            row = scan(root / "metadata", root)["acl"][2026]

        self.assertEqual(row["pdfs"], 0)
        self.assertEqual(row["invalid_pdfs"], 1)

    def test_scan_collects_papers_without_a_valid_pdf(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            metadata = root / "metadata/acl"
            metadata.mkdir(parents=True)
            pdf = root / "papers/acl/2026/bad.pdf"
            pdf.parent.mkdir(parents=True)
            pdf.write_bytes(b"%PDF-1.7\n" + b"x" * 4096)
            good = root / "papers/acl/2026/good.pdf"
            good.write_bytes(b"%PDF-1.7\n" + b"x" * 1024 + b"\n%%EOF\n")
            (metadata / "acl_2026.json").write_text(json.dumps([
                {"id": "good", "pdf_path": "papers/acl/2026/good.pdf"},
                {"id": "bad", "pdf_path": "papers/acl/2026/bad.pdf"},
                {"id": "none"},
            ]), encoding="utf-8")

            gaps = []
            scan(root / "metadata", root, pdf_gaps=gaps)

        self.assertEqual(gaps, [("acl", 2026, "bad"), ("acl", 2026, "none")])

    def test_pdf_gap_is_documented_only_by_a_matching_row(self):
        doc = (
            "# Known issues\n\n"
            "## Papers without a valid PDF\n\n"
            "| Venue | Year | Paper | Problem |\n|---|---:|---|---|\n"
            "| AAMAS | 2023 | T<br>`p58` | Missing |\n"
            "| NeurIPS | 2025 | [T](https://openreview.net/forum?id=1K28gV5MeF)<br>`1K28gV5MeF` | Truncated |\n"
            "| ACL | 1979 | [T](https://aclanthology.org/P79-1001/)<br>`P79-1001` | See `P79-1024` |\n"
            "| AAMAS | 2024 | T<br>`other` | See 2023 `p58` |\n"
            "| EACL | 2003 | T<br>`E03-1062` | ACL |\n"
            "| ACL | 2003 | `E03-1062` | Old format without a title |\n\n"
            "## PDFs from a non-official copy\n\n"
            "| ACL | 1979 | T<br>`P79-1024` | arXiv |\n"
        )
        gaps = [
            ("aamas", 2023, "p58"),        # documented
            ("neurips", 2025, "1K28gV5MeF"), # documented with a link
            ("aamas", 2024, "p58"),        # same id, other year
            ("neurips", 2025, "1K28gV5"),  # id prefix only
            ("acl", 1979, "P79-1024"),     # row in another section
            ("acl", 2003, "E03-1062"),     # venue mentioned outside the venue column
        ]

        self.assertEqual(undocumented_pdf_gaps(gaps, doc), gaps[2:])

    def test_pdf_gaps_are_undocumented_without_the_section(self):
        gaps = [("aamas", 2023, "p58")]
        self.assertEqual(
            undocumented_pdf_gaps(gaps, "| AAMAS | 2023 | T<br>`p58` |\n"), gaps)


if __name__ == "__main__":
    unittest.main()
