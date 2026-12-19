# -*- encoding: utf-8 -*-

import re
from urllib.parse import urlparse

rg_re = re.compile('(https?://www[.]researchgate[.]net/)(.*)(publication/[0-9]*)_.*/links/[0-9a-f]*.pdf')

# This section defines a priority order on the links retrieved from APIs
domain_priority = {
        'ncbi.nlm.nih.gov': 50,        # PubMed or PubMed Central: official version too, preferred for links.
        'www.ncbi.nlm.nih.gov': 50,
        'pmc.ncbi.nlm.nih.gov': 50,
        'doi.org': 40,                 # Links to the publisher's version in most of the cases
        'dx.doi.org': 40,              # Links to the publisher's version in most of the cases
        'arxiv.org' : 30,              # Curated repository
        'hdl.handle.net': 20,          # Institutional repositories
        'citeseerx.ist.psu.edu': 15,   # Preprints crawled on the web
        'osti.gov': 10,                # Good but Citation bot converts it to useless parameter without OA info.
        'pdfs.semanticscholar.org': 5, # Vanishes often.
}
# Academia.edu and ResearchGate are not ranked here, they are at an equal (lowest) priority
domain_blacklist = [
    'www.researchgate.net',
    # Publisher links are redundant with DOI links and often become inaccessible.
    'aaccjnls.org',
    'aacrjournals.org',
    'aanda.org',
    'aappublications.org',
    'ahajournals.org',
    'ajol.info',
    'ajronline.org',
    'americanarchivist.org',
    'amjbot.org',
    'ams.org',
    'annals.org',
    'annualreviews.org',
    'asm.org',
    'aspetjournals.org',
    'babel.hathitrust.org',
    'biochemsoctrans.org',
    'biologists.org',
    'bioone.org',
    'bloodjournal.org',
    'cambridge.org',
    'cell.com',
    'cshlp.org',
    'degruyter.com',
    'diabetesjournals.org',
    'dl.acm.org',
    'doaj.org',
    'doi.org',
    'ersjournals.com',
    'erudit.org',
    'euppublishing.com',
    'fasebj.com',
    'futuremedicFine.com',
    'healio.com',
    'healthaffairs.org',
    'informs.org',
    'int-res.com',
    'intlpress.com',
    'iop.org',
    'jamanetwork.com',
    'jbc.org',
    'jimmunol.org',
    'jlr.org',
    'jneurosci.org',
    'journal.csj.jp',
    'journals.ametsoc.org',
    'journals.iucr.org',
    'journals.lww.com',
    'journals.sagepub.com',
    'journals.uchicago.edu',
    'jwildlifedis.org',
    'karger.com',
    'linkinghub.elsevier.com',
    'link.aps.org',
    'link.springer.com',
    'microbiologyresearch.org',
    'movementsciencemedia.org',
    'mscand.dk',
    'msp.org',
    'mdpi.com',
    'nature.com',
    'nejm.org',
    'neurology.org',
    'nrcresearchpress.com',
    'oceanrep.geomar.de',
    'onlinelibrary.wiley.com',
    'oup.com',
    'parasite-journal.org',
    'physiology.org',
    'plos.org',
    'plosone.org',
    'pubs.acs.org',
    'pubs.aeaweb.org',
    'rcpsych.org',
    'reproduction-online.org',
    'royalsocietypublishing.org',
    'rsc.org',
    'sciencedirect.com',
    'sciencemag.org',
    'scitation.org',
    'spandidos-publications.com',
    'springer.com',
    'tandfonline.com',
    'thelancet.com',
    'thieme-connect.de',
    'ucpress.edu',
    # Repositories with too many false positives
    'library.tue.nl',
    'opengrey.eu',
    'orbilu.uni.lu',
    'orbit.dtu.dk',
    'pangaea.de',
    'scielo.br',
]

keyword_blacklist = [
    'estringido.pdf',
    'hdl.handle.net/10068',
]

# Domains which never require subscription in [[w:en:WP:URLACCESS]] sense
domains_no_subscription = [
    'academia.edu',
    'adsabs.harvard.edu',
    'archive.org',
    'biodiversitylibrary.org',
    'dib.ie',
    'eudml.org',
    'nih.gov',
    'persee.fr',
    'repository.si.edu',
    'researchgate.net',
    'semanticscholar.org',
    'zenodo.org',
]

domain_re = re.compile(r'\s*(https?|ftp)://(([a-zA-Z0-9-_]+\.)+[a-zA-Z]+)(:[0-9]+)?/?')
def extract_domain(url):
    match = domain_re.match(url)
    if match:
        return match.group(2)

def link_rank(url):
    if 'www.ncbi.nlm.nih.gov/pubmed/' in url or 'europepmc.org/abstract/med/' in url:
        return 20
    return (- domain_priority.get(extract_domain(url), 0))

def sort_links(urls):
    return sorted(urls, key=link_rank)

def is_blacklisted(url):
    for keyword in keyword_blacklist:
        if keyword in url:
            return True
    subdomain = extract_domain(url)
    for domain in domain_blacklist:
        if domain in subdomain:
            return True
    return False

def is_no_subscription(url):
    url_domain = urlparse(url).netloc
    for domain in domains_no_subscription:
        if domain in url_domain:
            return True
    return False
