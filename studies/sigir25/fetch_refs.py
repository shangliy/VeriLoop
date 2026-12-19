"""Fetch public Crossref metadata for the selected DOIs. Cache outside the repository."""

import json
import re
import sys
import time
from pathlib import Path
from urllib.request import urlopen
from urllib.error import URLError

if __name__ == "__main__":
    folder = Path(sys.argv[2])
    folder.mkdir(exist_ok=True)
    for i, row in enumerate(json.loads(Path(sys.argv[1]).read_text()), 1):
        doi = row["doi"]
        assert re.fullmatch(r"10\.1145/3726302\.\d+", doi)
        file = folder / doi.split("/")[-1]
        if file.exists():
            continue
        try:
            with urlopen("https://api.crossref.org/works/" + doi, timeout=10) as f:
                data = json.load(f)["message"]
            if data["DOI"].lower() != doi:
                raise ValueError("wrong DOI")
            file.write_text(json.dumps(data["reference"]))
        except (URLError, TimeoutError, ValueError, KeyError) as error:
            print(i, str(error)[:70], flush=True)
        time.sleep(0.4)
