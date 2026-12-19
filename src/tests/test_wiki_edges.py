from types import SimpleNamespace
from unittest.mock import patch

import pytest
import requests
from markupsafe import Markup

from oabot import main
from oabot.wikirender import wikirender


@pytest.mark.parametrize('text, allowed', [
    ('{{cite journal|title=Example}}', True),
    ('{{bots|deny=Other, OABOT }}', False),
    ('{{bots|deny=all}}', False),
    ('{{bots|deny=none}}', True),
    ('{{bots|deny=Other}}', True),
    ('{{bots|allow=none}}', False),
    ('{{bots|allow=Other, OAbot}}', True),
    ('{{bots|allow=all}}', True),
])
def test_bot_lists(text, allowed):
    assert main.bot_is_allowed(text, ' OAbot ') is allowed


@patch('oabot.main.requests.get')
def test_revision_preserves_unicode_and_wikitext(get):
    content = 'Café — {{cite journal|title=Δ}}'
    page = {'pageid': 42, 'revisions': [{'*': content}]}
    get.return_value.json.return_value = {'query': {'pages': {'42': page}}}
    assert main.get_page_over_api('Café & Δ') == content
    assert get.call_args.kwargs['params']['titles'] == 'Café & Δ'


@patch('oabot.main.requests.get')
def test_missing_page_and_http_error_are_distinct(get):
    response = get.return_value
    response.json.return_value = {'query': {'pages': {'-1': {'missing': ''}}}}
    with pytest.raises(ValueError, match='Invalid page'):
        main.get_page_over_api('Missing')
    response.raise_for_status.side_effect = requests.HTTPError('503')
    with pytest.raises(requests.HTTPError):
        main.get_page_over_api('Unavailable')
    response.json.assert_called_once()


@pytest.mark.parametrize('autoescape', [True, False])
@patch('oabot.wikirender.requests.get')
def test_render_links_and_escape_mode(get, autoescape):
    html = '<a href="/wiki/Example">A</a> <a href="https://example.org">B</a>'
    get.return_value.json.return_value = {'parse': {'text': {'*': html}}}
    result = wikirender(SimpleNamespace(autoescape=autoescape), '[[Example]]')
    assert result == ('<a target="_blank" href="https://en.wikipedia.org/wiki/Example">A</a> '
                      '<a target="_blank" href="https://example.org">B</a>')
    assert isinstance(result, Markup) is autoescape


@pytest.mark.parametrize('payload', [{}, {'parse': {}}, {'parse': {'text': {'*': ''}}}])
@patch('oabot.wikirender.requests.get')
def test_empty_render_preserves_unmarked_source(get, payload):
    get.return_value.json.return_value = payload
    source = 'A & B'
    result = wikirender(SimpleNamespace(autoescape=True), source)
    assert result == source
    assert not isinstance(result, Markup)


@patch('oabot.main.get_oa_link')
def test_excluded_and_open_citations_skip_lookup(lookup):
    text = '{{cite book|title=A|doi=10.1234/a}} {{cite journal|title=B|pmc=123}}'
    edits = list(main.add_oa_links_in_references(text, 'Example'))
    assert [(e.index, e.classification) for e in edits] == [
        (0, 'ignored'), (1, 'already_open')]
    assert all(e.json()['proposed_change'] == '' for e in edits)
    lookup.assert_not_called()
