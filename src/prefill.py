#!/usr/bin/python3
# -*- coding: utf-8  -*-
""" Script to get OAbot suggestions for all English Wikipedia pages """
#
# (C) CAPSH, 2020
#
# Distributed under the terms of the MIT license.
#

from multiprocessing import Pool, TimeoutError
import pywikibot
import argparse
import random
import requests
from app import get_proposed_edits, app
from time import sleep


def worker(title=None):
    print(title)
    try:
        get_proposed_edits(page_name=title,
                           force=False,
                           follow_redirects=True,
                           only_doi=True)
    except:
        sleep(60)
    sleep(0.1)


def prefill_cache(max_pages=5000):
    if max_pages < 0:
        raise ValueError("max_pages must be non-negative")
    if max_pages == 0:
        return
    print("INFO: Getting the list of pages to work on")
    site = pywikibot.Site()
    # pages = pywikibot.Page(site, 'Module:Citation/CS1'
    #                        ).embeddedin(namespaces=[0])
    pages = pywikibot.Page(site, 'Doi (identifier)'
                           ).backlinks(namespaces=[0])
    sortedpages = []
    # TODO: Use timestamp to allow working only on recently updated pages
    for p in pages:
        sortedpages.append(p.title())
    random.shuffle(sortedpages)
    sortedpages = sortedpages[:max_pages]

    print(("INFO: Will start working on {} pages".format(len(sortedpages))))
    # Takes almost 1 GB of RAM. With 20 processes, more than 1 CPU is needed.
    with Pool(processes=10) as pool:
        result = pool.map_async(worker, sortedpages, 100)
        while True:
            try:
                result.get(12000)
            except TimeoutError:
                print("WARNING: One chunk timed out")
            else:
                break


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('max_pages', nargs='?', type=int, default=5000000,
                        help='maximum number of pages to process')
    args = parser.parse_args(argv)
    if args.max_pages < 0:
        parser.error('max_pages must be non-negative')
    prefill_cache(args.max_pages)


if __name__ == '__main__':
    main()
