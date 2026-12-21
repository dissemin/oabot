Wikipedia OAbot [![Build Status](https://travis-ci.org/dissemin/oabot.svg?branch=master)](https://travis-ci.org/dissemin/oabot)
===============

This tool looks for [open access](https://en.wikipedia.org/wiki/Open_access) versions
of [references in Wikipedia articles](https://en.wikipedia.org/wiki/Wikipedia:Citing_sources). (For now only the English Wikipedia.)

It relies on the [Unpaywall](https://unpaywall.org) API (and it used to use [Dissemin](http://dev.dissem.in/api.html) before [it closed in 2025](https://association.dissem.in/dissemin-closure.html)).

[Start editing citations](https://tools.wmflabs.org/oabot/)
-----------------------------------------------------

[Report any issues on Phabricator](https://phabricator.wikimedia.org/tag/oabot/)
------------------------------------------------------------

OAbot requires Python 3 for bot.py due to the pywikibot dependency (which can be ignored if you don't run bot.py). The latest version tested with Python 2 is tagged as `python2`.

Backlog estimates
-----------------

The home and review pages show a snapshot of pending citation suggestions
in the human-review cache. Rejected suggestions and entries without a
proposed change are excluded; bot-only caches are not counted. The estimate
reflects cached suggestions, which can become stale as Wikipedia is edited.

The Toolforge CronJob in `cronjobs.yaml` refreshes the snapshot every 15
minutes and does not overlap its own runs. Deploy that job along with the
application. For a local or non-Toolforge installation, run this periodically
from the same directory as the web application (normally `src`):

```sh
python -m oabot.backlog
```

The job writes `backlog-summary.json` beside the cache directory. Requests
read that small file instead of enumerating or opening individual cache files.
A missing or invalid snapshot is shown as unavailable. If a refresh fails,
the previous snapshot remains available with its original timestamp. Counts
from partially unreadable caches are identified as incomplete estimates.
Adjust the schedule if a full scan is too costly for the hosting environment.

To test the summarizer and its shared display locally:

```sh
PYTHONPATH=src python -m unittest discover -s src/tests -p 'test_backlog.py'
```

Local installation and usage instructions:
* Clone the repository on your computer and enter the project directory.
* Install dependencies with `pip install -r requirements.txt`.
* Create a database config with `cp dbconfig.py.in dbconfig.py` (this database is used to store edit counts)
* Serve the application with a [WSGI](http://enwp.org/WSGI)-enabled server, using `app.py`, or run the application locally with `python app.py`, which serves the tool on `http://localhost:5000/`.
* To run the tool in production, set up the `config.yaml` with the tool's secrets.
* To run the bot, follow the [pywikibot instructions](https://wikitech.wikimedia.org/wiki/Help:Toolforge/Pywikibot) and make sure the `user-config.py` file with credentials is in [one of the relevant directories](https://www.mediawiki.org/wiki/Manual:Pywikibot/user-config.py), for example the working directory of bot.py.
