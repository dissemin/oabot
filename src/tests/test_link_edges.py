import mwparserfromhell
import pytest

from oabot.arguments import arxiv_argument, doi_argument, hdl_argument, url_argument
from oabot.ranking import is_blacklisted, is_no_subscription, sort_links


def citation(fields):
    return mwparserfromhell.parse('{{cite journal|' + fields + '}}').filter_templates()[0]


@pytest.mark.parametrize('value, free', [
    ('https://example.org/Article.PDF?download=1', True),
    ('https://example.org/paper.pdf#page=2', True),
    ('https://example.org/paper.pdf.html', False),
    ('https://example.org/paper.pdf/preview', False),
    ('   ', False),
])
def test_pdf_access_from_url_alias(value, free):
    assert url_argument.present_and_free(citation('URL= ' + value + ' ')) is free


def test_identifier_precedence_and_empty_alias_fallback():
    assert doi_argument.get(citation('doi= 10.1/a |DOI=10.1/b')) == '10.1/a'
    assert doi_argument.get(citation('doi=  |DOI= 10.1/b ')) == '10.1/b'
    assert not doi_argument.present_and_free(citation('doi-access=free'))
    assert not doi_argument.present_and_free(citation('doi=10.1/a|doi-access=limited'))
    assert doi_argument.present_and_free(citation('DOI=10.1/a|doi-access= free '))


def test_hathitrust_handle_decodes_identifier_and_drops_options():
    url = 'https://babel.hathitrust.org/cgi/imgsrv/download/pdf?id=uc1.%24b123;seq=4'
    assert hdl_argument.extract(url) == '2027/uc1.$b123'


@pytest.mark.parametrize('path, identifier', [
    ('pdf/2301.01234v12.pdf', '2301.01234'),
    ('abs/astro-ph/9901234v2', 'astro-ph/9901234'),
    ('abs/not-an-id', None),
])
def test_arxiv_versions(path, identifier):
    assert arxiv_argument.extract('https://arxiv.org/' + path) == identifier


def test_stable_ranking_prefers_full_text_to_abstracts():
    abstract = 'https://europepmc.org/abstract/med/123'
    first = 'https://first.example.org/paper'
    second = 'https://second.example.org/paper'
    preprint = 'https://arxiv.org/abs/2301.01234'
    links = [abstract, first, preprint, second]
    assert sort_links(links) == [preprint, first, second, abstract]
    assert links == [abstract, first, preprint, second]


def test_link_filters_distinguish_domain_from_path():
    assert is_blacklisted('https://example.org/restringido.pdf')
    assert is_blacklisted('https://www.nature.com/article')
    assert not is_blacklisted('https://example.org/nature.com/article')
    assert is_no_subscription('https://www.ncbi.nlm.nih.gov/article')
    assert not is_no_subscription('https://example.org/archive.org/article')
