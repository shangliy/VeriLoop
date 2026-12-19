"""Resolve only otherwise missing reference titles by DOI."""

import sys
import json
import time
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import quote
from urllib.error import URLError

if __name__ == "__main__":
    folder = Path(sys.argv[2])
    sources = json.loads(Path(sys.argv[1]).read_text())
    cache = folder / "resolved"
    extra = json.loads(cache.read_text()) if cache.exists() else {}
    for i in [42]:
        doi = sources[i - 1]["doi"]
        for r in json.loads((folder / doi.split("/")[-1]).read_text()):
            key = r.get("DOI")
            if not key or key in extra:
                continue
            try:
                with urlopen(
                    "https://api.crossref.org/works/" + quote(key, safe="/"), timeout=8
                ) as res:
                    d = json.load(res)["message"]
                if d["DOI"].casefold() != key.casefold():
                    continue
                extra[key] = {
                    "article-title": d["title"][0],
                    "year": d["published"]["date-parts"][0][0],
                }
                cache.write_text(json.dumps(extra))
            except (URLError, TimeoutError, KeyError, ValueError, IndexError):
                pass
            time.sleep(0.4)
    print(len(extra))
