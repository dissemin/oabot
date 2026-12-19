# -*- encoding: utf-8 -*-


import json
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

import requests

from oabot import main
from oabot.main import TemplateEdit, mwparserfromhell

def location(url, *, landing_page=None, host_type="repository", **extra):
    """Synthetic Unpaywall location, not a claim about current API data."""
    return {
        "url": url,
        "url_for_landing_page": landing_page if landing_page is not None else url,
        "host_type": host_type,
        **extra,
    }


def response(url, *, status=200, headers=None, payload=None):
    result = requests.Response()
    result.url = url
    result.status_code = status
    result.headers.update(headers or {})
    if payload is not None:
        result._content = json.dumps(payload).encode("utf-8")
    return result


class TemplateEditTests(unittest.TestCase):

    def setUp(self):
        self.head_responses = {}
        self.get = self.start_patch(main.requests, "get", self.unexpected_get)
        self.head = self.start_patch(main.SESSION, "head", self.mock_head)
        self.start_patch(main, "sleep", lambda _: None)

    def start_patch(self, obj, name, side_effect):
        patcher = patch.object(obj, name, side_effect=side_effect)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def unexpected_get(self, url, **kwargs):
        self.fail("Unexpected GET: " + url)

    def mock_head(self, url, **kwargs):
        self.assertIn(url, self.head_responses, "Unexpected HEAD: " + url)
        return self.head_responses[url]

    def head_response(self, url, *, status=200, headers=None):
        self.head_responses[url] = response(url, status=status, headers=headers)

    def unpaywall(self, doi, status, locations=(), **extra):
        payload = {"oa_status": status, "oa_locations": list(locations), **extra}

        def get(url, **kwargs):
            parsed = urlsplit(url)
            self.assertEqual(parsed.scheme, "https")
            self.assertEqual(parsed.hostname, "api.unpaywall.org")
            self.assertTrue(parsed.path.startswith("/v2/"))
            # Accept the legacy colon prefix without requiring it forever.
            self.assertEqual(parsed.path[len("/v2/"):].lstrip(":").casefold(),
                             doi.casefold())
            return response(url, payload=payload)

        self.get.side_effect = get
        self.addCleanup(self.get.assert_called_once)

    def propose_change(self, text, page_name='Test page', only_doi=True):
        wikicode = mwparserfromhell.parse(text)
        for template in wikicode.filter_templates():
            edit = TemplateEdit(template, page_name)
            edit.propose_change(only_doi)
            return edit

    def test_add_arxiv(self):
        url = "https://arxiv.org/abs/1804.09042"
        self.unpaywall("10.1007/s11075-018-0599-7", "green", [location(url)])
        self.head_response(url)
        edit = self.propose_change("""
{{Cite journal|last=McLachlan|first=Robert I.|last2=Offen|first2=Christian|date=2019|title=Symplectic integration of boundary value problems|journal=Numerical Algorithms|language=en|volume=81|issue=4|pages=1219–1233|doi=10.1007/s11075-018-0599-7}}
        """)
        self.assertEqual("arxiv=1804.09042|", edit.proposed_change)

    # Prefer a full text identifier over dead candidates and abstract links.
    def test_add_pmc(self):
        dead = "https://www.ncbi.nlm.nih.gov/pmc/articles/PMC1111111/"
        pmc = "https://www.ncbi.nlm.nih.gov/pmc/articles/PMC3731883/"
        abstract = "https://www.ncbi.nlm.nih.gov/pubmed/23930038/"
        publisher = location("https://example.org/publisher", host_type="publisher")
        self.unpaywall("10.4103/0973-7847.112853", "green", [
            publisher, location(dead), location(pmc), location(abstract)])
        self.head_response(dead, status=404)
        self.head_response(pmc)
        edit = self.propose_change("""
{{Cite journal|doi=10.4103/0973-7847.112853|title=Phytochemistry and medicinal properties of Phaleria macrocarpa (Scheff.) Boerl. Extracts|journal=Pharmacognosy Reviews|volume=7|issue=13|pages=73–80|year=2013|last1=Altaf|first1=Rabia}}
        """)
        self.assertEqual("pmc=3731883|", edit.proposed_change)

    # A closed paper must not acquire a link from a similarly titled paper.
    def test_similartitle(self):
        self.unpaywall("10.1111/j.1399-0039.2005.00379.x", "closed")
        edit = self.propose_change("""
{{cite journal  |vauthors=Marsh SG, Albert ED, Bodmer WF, etal | title = Nomenclature for factors of the HLA system, 2004 | journal = Tissue Antigens | volume = 65 | issue = 4 | pages = 301–69 | year = 2005 | pmid = 15787720 | doi = 10.1111/j.1399-0039.2005.00379.x }}
        """)
        self.assertEqual("", edit.proposed_change)

    # Test a dead URL
    def test_add_naldc(self):
        url = "https://naldc.nal.usda.gov/naldc/download.xhtml?id=42375&content=PDF"
        self.unpaywall("10.1016/j.chroma.2005.05.009", "green", [location(url)])
        self.head_response(url, status=404)
        edit = self.propose_change("""
{{cite journal|doi=10.1016/j.chroma.2005.05.009|pmid=16007998|title=Determination of citrulline in watermelon rind|journal=Journal of Chromatography A|volume=1078|issue=1–2|pages=196–200|year=2005|last1=Rimando|first1=Agnes M.}}
        """)
        self.assertEqual("", edit.proposed_change)
        self.head.assert_called_once_with(url, timeout=10)

    # Test add handle and hdl-access
    def test_add_hdl(self):
        hdl = "https://hdl.handle.net/2027.42/134769"
        pdf = "https://deepblue.lib.umich.edu/example.pdf"
        self.unpaywall("10.1118/1.597446", "green", [
            location(pdf, landing_page=hdl)])
        self.head_response(hdl)
        edit = self.propose_change("""
{{cite journal|last1=Fraass|first1=Benedick A.|title=The development of conformal radiation therapy|journal=Medical Physics|date=1995|volume=22|issue=11|pages=1911–1921|doi=10.1118/1.597446|pmid=8587545}}
        """)
        self.assertEqual("hdl=2027.42/134769|hdl-access=free|", edit.proposed_change)

    # Mark an already-present Handle as free only when the lookup matches.
    def test_existing_hdl(self):
        url = "https://hdl.handle.net/10045/4837"
        self.unpaywall("10.14198/RHM1997.16.17", "green", [location(url)])
        self.head_response(url)
        edit = self.propose_change("""
{{cite journal |last1=Iborra |first1=Vicent Ribes |title=Nuevos datos biográficos sobre Juan de Miralles |journal=Revista de Historia Moderna |date=15 October 1997 |issue=16 |pages=370–371 |doi=10.14198/RHM1997.16.17|doi-access=free |hdl=10045/4837 }}
        """)
        self.assertEqual("hdl-access=free|", edit.proposed_change)

    def test_existing_hdl_access(self):
        url = "https://hdl.handle.net/11250/2473880"
        self.unpaywall("10.1016/j.aquaculture.2015.09.013", "green", [location(url)])
        self.head_response(url)
        edit = self.propose_change("""
{{Cite journal |last1=Lerfall |first1=Jørgen |last2=Bendiksen |first2=Eldar Åsgard |last3=Olsen |first3=Jan Vidar |last4=Morrice |first4=David |last5=Østerlie |first5=Marianne |date=2016-01-20 |title=A comparative study of organic- versus conventional farmed Atlantic salmon. I. Pigment and lipid content and composition, and carotenoid stability in ice-stored fillets |journal=Aquaculture |volume=451 |pages=170–177 |doi=10.1016/j.aquaculture.2015.09.013 |hdl=11250/2473880|hdl-access=free }}
        """)
        self.assertEqual("", edit.proposed_change)

    # Do not add URL redundant with existing DOI even if doi-access missing
    def test_existing_oadoi(self):
        publisher = location("https://journals.plos.org/example", host_type="publisher")
        self.unpaywall("10.1371/journal.pone.0128674", "gold", [publisher],
                       best_oa_location=publisher)
        edit = self.propose_change("""
{{cite journal |last1=Blakeslee |first1=April M. H. |title=Assessing the Effects of Trematode Infection on Invasive Green Crabs in Eastern North America |journal=PLOS ONE |date=1 June 2015 |volume=10 |issue=6 |doi=10.1371/journal.pone.0128674 }}
        """, only_doi=True)
        self.assertEqual("doi-access=free|", edit.proposed_change)
        self.head.assert_not_called()

    def test_uppercase_arxiv(self):
        edit = self.propose_change("""
{{Cite journal|last=Prpić|first=John|last2=Shukla|first2=Prashant P.|last3=Kietzmann|first3=Jan H.|last4=McCarthy|first4=Ian P.|date=2015-01-01|title=How to work a crowd: Developing crowd capital through
crowdsourcing|url=http://www.sciencedirect.com/science/article/pii/S0007681314001438|journal=Business Horizons|volume=58|issue=1|pages=77–85|doi=10.1016/j.bushor.2014.09.005|ARXIV=1702.04214}}
        """)
        self.assertEqual('', edit.proposed_change)
        self.get.assert_not_called()
        self.head.assert_not_called()

    # Test a book which is not open access but has a review which is
    def test_book(self):
        edit = self.propose_change("""
{{Citation |last=Kandel |first=Eric R. |year=2012 |title=The Age of Insight: The Quest to Understand the Unconscious in Art, Mind, and Brain, from Vienna 1900 to the Present |publisher=Random House|location=New York |isbn=978-1-4000-6871-5}}"
        """)
        self.assertEqual('', edit.proposed_change)
        self.get.assert_not_called()
        self.head.assert_not_called()

    def test_closed_url_access_elsevier(self):
        self.unpaywall("10.1016/S0305-750X(00)00113-3", "closed")
        edit = self.propose_change("""
{{cite journal |last1=de Janvry |first1=Alain |last2=Sadoulet |first2=Elisabeth |title=Income Strategies Among Rural Households in Mexico: The Role of Off-farm Activities |journal=World Development |date=1 March 2001 |volume=29 |issue=3 |pages=467–480 |doi=10.1016/S0305-750X(00)00113-3 |url=https://www.sciencedirect.com/science/article/abs/pii/S0305750X00001133 |language=en |issn=0305-750X}}"
        """)
        self.assertEqual('url-access=subscription|', edit.proposed_change)

    def test_closed_url_access_jstor(self):
        doi = "10.2307/1420158"
        self.unpaywall(doi, "closed")
        self.head_response("https://doi.org/" + doi, status=302,
                           headers={"Location": "https://www.jstor.org/stable/1420158"})
        edit = self.propose_change("""
{{Cite journal |last=Zangwill |first=O. L. |date=1964 |title=Review of Somatosensory Changes after Penetrating Brain Wounds in Man |url=https://www.jstor.org/stable/1420158 |journal=The American Journal of Psychology |volume=77 |issue=2 |pages=340-341 |doi=10.2307/1420158 |jstor=1420158 }}"
        """)
        self.assertEqual('url-access=subscription|', edit.proposed_change)

    # Don't add an url-access parameter if there is one already.
    def test_existing_url_access(self):
        edit = self.propose_change("""
{{Citation  | last = Peggy  | first = Klaus  | title = The Hard Truth About Soft Skills: Workplace Lessons Smart People Wish They'd Learned Sooner  | publisher = HarperCollins  | year = 2008  | isbn = 978-0-061-28414-4  | url-access = registration  | url = https://archive.org/details/hardtruthaboutso00klau  }}"
        """)
        self.assertEqual('', edit.proposed_change)
        self.get.assert_not_called()
        self.head.assert_not_called()

    # Don't make changes for a seemingly closed DOI with a functioning PDF link.
    def test_existing_url_closed_access(self):
        doi = "10.2307/23291073"
        self.unpaywall(doi, "closed")
        self.head_response("https://doi.org/" + doi, status=302,
                           headers={"Location": "https://www.jstor.org/stable/23291073"})
        pdf = ("https://digitalcommons.usu.edu/cgi/viewcontent.cgi?"
               "referer=&httpsredir=1&article=1052&context=mormonhistory")
        self.head_response(pdf, headers={"Content-Type": "application/pdf",
                                         "Content-Length": "20000"})
        edit = self.propose_change("""
{{cite journal |last1=Shepard |first1=William |last2=Marquardt |first2=H. Michael |title=Lyman E. Johnson: Forgotten Apostle |journal=[[Journal of Mormon History]] |date=Winter 2010 |volume=36 |issue=1 |page=93 |doi=10.2307/23291073 |jstor=23291073 |url=https://digitalcommons.usu.edu/cgi/viewcontent.cgi?referer=&httpsredir=1&article=1052&context=mormonhistory |access-date=6 May 2021 }}
        """)
        self.assertEqual('', edit.proposed_change)

    # Add a PMC identifier even if the DOI is gold OA.
    def test_add_pmc_gold_oa(self):
        pmc = "https://www.ncbi.nlm.nih.gov/pmc/articles/PMC3871558/"
        publisher = location("https://journals.plos.org/example", host_type="publisher")
        self.unpaywall("10.1371/journal.pone.0082948", "gold",
                       [publisher, location(pmc)], best_oa_location=publisher)
        self.head_response(pmc)
        edit = self.propose_change("""
{{cite journal | last1=Lit | first1=Lisa | title=Differences in Behavior and Activity Associated with a Poly(A) Expansion in the Dopamine Transporter in Belgian Malinois | journal=PLOS ONE | publisher=Public Library of Science (PLoS) | volume=8 | issue=12 | date=23 Dec 2013 | issn=1932-6203 | doi=10.1371/journal.pone.0082948 | page=e82948 | doi-access=free | pmid=24376613 }}
        """)
        self.assertEqual('pmc=3871558|', edit.proposed_change)

    # T354471: Ignore arxiv URL from CiteSeerX
    def test_add_no_arxiv_from_citeseerx(self):
        # The landing page is a CiteSeerX record, not an arXiv identifier.
        landing = "https://citeseerx.ist.psu.edu/viewdoc/summary?doi=10.1.1.492.3416"
        download = landing.replace("/summary", "/download")
        self.unpaywall("10.2307/2004316", "green", [location(download, landing_page=landing)])
        self.head_response(download)
        edit = self.propose_change("""
{{Cite journal |last=S. |first=D. |date=1966 |title=Review of Mathematical Methods in Physics |journal=Mathematics of Computation |volume=20 |issue=93 |pages=188–189 |doi=10.2307/2004316 |jstor=2004316 |issn=0025-5718 }}
        """)
        self.assertEqual('citeseerx=10.1.1.492.3416|', edit.proposed_change)

    # Old identifier format prefers the subject prefix
    # https://info.arxiv.org/help/arxiv_identifier_for_services.html
    def test_add_arxiv_from_citeseerx(self):
        landing = "https://citeseerx.ist.psu.edu/viewdoc/summary?doi=10.1.1.492.3416"
        arxiv = "https://arxiv.org/abs/math/0209357"
        self.unpaywall("10.1002/rsa.20071", "green", [
            location(landing), location(arxiv)])
        self.head_response(arxiv)
        edit = self.propose_change("""
{{cite journal|first1=Aris|last1=Anagnostopoulos|first2=Ioannis|last2=Kontoyiannis|first3=Eli|last3=Upfal|title=Steady state analysis of balanced‐allocation routing|journal=Random Structures & Algorithms|date=2005-07|pages=446–467|volume=26|issue=4|doi=10.1002/rsa.20071}}
        """)
        self.assertEqual('arxiv=math/0209357|', edit.proposed_change)

    # The correctly identified 1922 paper has a PMC copy.
    def test_add_pmc_dupe_title(self):
        pmc = "https://www.ncbi.nlm.nih.gov/pmc/articles/PMC1085149/"
        self.unpaywall("10.1073/pnas.8.10.283", "gold", [location(pmc)], year=1922)
        self.head_response(pmc)
        edit = self.propose_change("""
{{cite journal|title=New properties of all real functions|first=Henry|last=Blumberg|journal=Proceedings of the National Academy of Sciences|volume=8|issue=1|year=1922|pages=283–288 |doi=10.1073/pnas.8.10.283 |pmid=16586898 |doi-access=free }}
        """)
        self.assertEqual('pmc=1085149|', edit.proposed_change)

    def test_add_no_pmc_dupe_title(self):
        # Exercise the historical weak-title-match filter; this evidence
        # field was present in older Unpaywall responses.
        pmc = "https://www.ncbi.nlm.nih.gov/pmc/articles/PMC1085149/"
        weak_match = location(pmc, evidence="oa repository (via OAI-PMH title and first author match)")
        self.unpaywall("10.1090/S0002-9947-1922-1501216-9", "gold", [weak_match], year=1922)
        edit = self.propose_change("""
{{cite journal|title=New properties of all real functions|first=Henry|last=Blumberg|journal=Transactions of the American Mathematical Society|volume=24|date=September 1922|issue=2|page=113-128|doi=10.1090/S0002-9947-1922-1501216-9|doi-access=free|jstor=1989037|jstor-access=free}}
        """)
        self.assertEqual('', edit.proposed_change)
        self.head.assert_not_called()
