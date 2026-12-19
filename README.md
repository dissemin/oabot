Wikipedia OAbot [![Build Status](https://github.com/dissemin/oabot/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/dissemin/oabot/actions/workflows/ci.yml)
===============

This tool looks for [open access](https://en.wikipedia.org/wiki/Open_access) versions
of [references in Wikipedia articles](https://en.wikipedia.org/wiki/Wikipedia:Citing_sources). (For now only the English Wikipedia.)

It relies on the [Unpaywall](https://unpaywall.org) API (and it used to use [Dissemin](http://dev.dissem.in/api.html) before [it closed in 2025](https://association.dissem.in/dissemin-closure.html)).

[Start editing citations](https://tools.wmflabs.org/oabot/)
-----------------------------------------------------

[Report any issues on Phabricator](https://phabricator.wikimedia.org/tag/oabot/)
------------------------------------------------------------

OAbot requires Python 3 for bot.py due to the pywikibot dependency (which can be ignored if you don't run bot.py). The latest version tested with Python 2 is tagged as `python2`.

Local installation and usage instructions:
* Clone the repository on your computer and enter the project directory.
* Install dependencies with `pip install -r requirements.txt`.
* Create a database config with `cp dbconfig.py.in dbconfig.py` (this database is used to store edit counts)
* Serve the application with a [WSGI](http://enwp.org/WSGI)-enabled server, using `app.py`, or run the application locally with `python app.py`, which serves the tool on `http://localhost:5000/`.
* To run the tool in production, set up the `config.yaml` with the tool's secrets.
* To run the bot, follow the [pywikibot instructions](https://wikitech.wikimedia.org/wiki/Help:Toolforge/Pywikibot) and make sure the `user-config.py` file with credentials is in [one of the relevant directories](https://www.mediawiki.org/wiki/Manual:Pywikibot/user-config.py), for example the working directory of bot.py.


Development and testing
-----------------------

Install the development dependencies and run the test suite from the repository root:

```sh
python -m pip install -r requirements-dev.txt
python -m pytest
python -m ruff check --select E9,F63,F7 src scripts
python scripts/check_repository.py
```

The tests use artificial HTTP responses rather than contacting Wikipedia,
Unpaywall, or publishers. The pytest configuration disables sockets during
test execution; dependency installation is the only step that needs package
network access. No live integration tests or Wikipedia credentials are needed.

GitHub Actions runs the offline suite on pull requests and pushes to
`master` with Python 3.11, 3.12, and 3.13. Ruff starts with a limited set of
checks compatible with the existing codebase. The repository check verifies
portable tracked paths and UTF-8, BOM-free, NFC-normalized source text.
