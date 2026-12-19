# -*- encoding: utf-8 -*-

import datetime
import os
import pickle
import tempfile

class OnDiskCache(object):
    def __init__(self, path):
        self.path = path
        self.store = {}
        self._dirty = set()
        self.ttl = datetime.timedelta(days=365)
        if path:
            self.load()

    def load(self):
        try:
            with open(self.path, 'rb') as f:
                self.store = pickle.load(f)
        except FileNotFoundError:
            self.store = {}
        self._dirty.clear()

    def fresh(self, date):
        return date+self.ttl > datetime.date.today()

    def prune(self):
        for k in list(self.store.keys()):
            d, v = self.store[k]
            if not self.fresh(d):
                del self.store[k]

    def save(self, reload_before=True):
        if reload_before:
            try:
                with open(self.path, 'rb') as f:
                    new_store = pickle.load(f)
            except FileNotFoundError:
                new_store = self.store.copy()
            # Only locally changed keys should replace values from disk.
            new_store.update({k: self.store[k]
                              for k in self._dirty if k in self.store})
        else:
            new_store = self.store.copy()

        new_store = {k: entry for k, entry in new_store.items()
                     if self.fresh(entry[0])}

        # Write beside the destination so replacement is atomic.
        directory = os.path.dirname(os.path.abspath(self.path))
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(mode='wb', dir=directory,
                                             delete=False) as f:
                temp_path = f.name
                pickle.dump(new_store, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp_path, self.path)
            temp_path = None
        finally:
            if temp_path is not None:
                try:
                    os.unlink(temp_path)
                except FileNotFoundError:
                    pass

        self.store = new_store
        self._dirty.clear()

    def __contains__(self, url):
        return url in self.store and self.fresh(self.store[url][0])
    
    def get(self, url):
        if url in self:
            return self.store[url][1]
        
    def set(self, url, val):
        self.store[url] = (datetime.date.today(), val)
        self._dirty.add(url)

    def print_contents(self):
        for k in self.store:
            print('\t'.join([str(self.store[k][1]), k]))

    def cached(self, fun):
        def new_fun(arg):
            cur_val = self.get(arg)
            if cur_val is not None:
                return cur_val
            new_val = fun(arg)
            self.set(arg, new_val)
            return new_val
        return new_fun
 
