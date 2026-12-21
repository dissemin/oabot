"""Periodically summarize the human-review cache without scanning it in HTTP requests."""

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

CACHE_DIRECTORY = Path('cache')
SUMMARY_PATH = Path('backlog-summary.json')
TIME_FORMAT = '%Y-%m-%d %H:%M UTC'


def count_pending(payload):
    """Return (pending suggestions, incomplete) for one cached page."""
    if not isinstance(payload, dict) or not isinstance(payload.get('proposed_edits'), list):
        return 0, True

    pending = 0
    incomplete = False
    for edit in payload['proposed_edits']:
        if not isinstance(edit, dict):
            incomplete = True
            continue
        if edit.get('classification') == 'rejected':
            continue
        change = edit.get('proposed_change')
        key = edit.get('orig_hash')
        if not isinstance(change, str) or not isinstance(key, str) or not key.strip():
            incomplete = True
            continue
        if change.strip():
            pending += 1
    return pending, incomplete


def summarize(cache_directory=CACHE_DIRECTORY):
    """Count pages and suggestions in the human-review cache.

    Failure to list the directory propagates to the caller, so a failed
    refresh cannot replace the last known totals with a misleading zero.
    """
    summary = {
        'pages': 0,
        'suggestions': 0,
        'skipped_files': 0,
        'updated_at': datetime.now(timezone.utc).strftime(TIME_FORMAT),
    }
    with os.scandir(cache_directory) as entries:
        for entry in entries:
            if not entry.name.endswith('.json'):
                continue
            try:
                if not entry.is_file(follow_symlinks=False):
                    continue
                with open(entry.path, encoding='utf-8') as source:
                    count, incomplete = count_pending(json.load(source))
            except FileNotFoundError:
                # The page was removed while scanning; it no longer contributes.
                continue
            except (OSError, ValueError):
                summary['skipped_files'] += 1
                continue

            if count:
                summary['pages'] += 1
                summary['suggestions'] += count
            if incomplete:
                summary['skipped_files'] += 1
    return summary


def refresh_summary(cache_directory=CACHE_DIRECTORY, summary_path=SUMMARY_PATH):
    """Publish a new snapshot atomically, keeping the old one if writing fails."""
    summary = summarize(cache_directory)
    summary_path = Path(summary_path)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode='w', encoding='utf-8', dir=summary_path.parent,
            prefix='.backlog-summary-', suffix='.tmp', delete=False,
        ) as target:
            temp_path = target.name
            json.dump(summary, target)
            target.write('\n')
        os.replace(temp_path, summary_path)
        temp_path = None
    finally:
        if temp_path is not None:
            try:
                os.unlink(temp_path)
            except FileNotFoundError:
                pass
    return summary


def read_summary(summary_path=SUMMARY_PATH):
    """Read only the small snapshot; never scan the cache from a web request."""
    try:
        with open(summary_path, encoding='utf-8') as source:
            summary = json.load(source)
        if not isinstance(summary, dict):
            return None
        for key in ('pages', 'suggestions', 'skipped_files'):
            value = summary.get(key)
            if type(value) is not int or value < 0:
                return None
        if summary['pages'] > summary['suggestions']:
            return None
        updated_at = summary.get('updated_at')
        if not isinstance(updated_at, str):
            return None
        datetime.strptime(updated_at, TIME_FORMAT)
    except (OSError, ValueError):
        return None
    return summary


if __name__ == '__main__':
    print(json.dumps(refresh_summary()))
