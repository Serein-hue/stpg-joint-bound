"""Fetch and validate the frozen public benchmark archives locally."""
from pathlib import Path
import urllib.request
import zipfile
import io

root = Path(__file__).resolve().parent / 'assets'
root.mkdir(exist_ok=True)
for name in ['den520d', 'warehouse-20-40-10-2-1']:
    for suffix in ['.map.zip', '.map-scen-random.zip']:
        file = root / (name + suffix)
        if not file.exists():
            request = urllib.request.Request(
                'https://movingai.com/benchmarks/mapf/' + file.name,
                headers={'User-Agent': 'STPG-research/1.0'})
            with urllib.request.urlopen(request, timeout=30) as response:
                payload = response.read()
            with zipfile.ZipFile(io.BytesIO(payload)) as archive:
                assert archive.testzip() is None
            file.write_bytes(payload)
        with zipfile.ZipFile(file) as archive:
            assert archive.testzip() is None
        print(file.name, file.stat().st_size, flush=True)
