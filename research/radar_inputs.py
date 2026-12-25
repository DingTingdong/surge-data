"""Opt-in inputs for radar research. Site code keeps its existing entry points."""

from contextlib import suppress
from hashlib import file_digest, sha256
from pathlib import Path
import inspect
import json
import os
import tempfile

import numpy as np
import pandas as pd

from radar_core import load_prices


def _price_files():
    root = Path("data")
    files = sorted((root / "history").glob("*.csv.gz"))
    current = root / "prices.csv"
    if current.exists():
        files.append(current)
    return files


def _signature(files):
    signature = []
    for path in files:
        info = path.stat()
        signature.append((str(path), info.st_dev, info.st_ino, info.st_size,
                          info.st_mtime_ns, info.st_ctime_ns))
    return signature


def _source_digest(path):
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def load_cached_prices(cache_dir):
    """Use the normal full-history loader and persist its exact normalized frame."""
    import fcntl

    import pyarrow as pa
    import pyarrow.parquet as pq

    directory = Path(cache_dir).expanduser().resolve()
    directory.mkdir(parents=True, exist_ok=True)
    files = _price_files()
    signature = _signature(files)
    manifest = {
        "format": 1,
        "loader": sha256(inspect.getsource(load_prices).encode()).hexdigest(),
        "versions": [pd.__version__, np.__version__, pa.__version__],
        "sources": [(str(path), _source_digest(path)) for path in files],
    }
    manifest_bytes = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
    key = sha256(manifest_bytes).hexdigest()
    destination = directory / f"{key}.parquet"
    _verify_source(signature)

    with (directory / f"{key}.lock").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if destination.exists():
            try:
                table = pq.read_table(destination, page_checksum_verification=True)
                if (table.schema.metadata or {}).get(b"radar_manifest") != manifest_bytes:
                    raise ValueError("Price cache manifest mismatch")
                result = table.to_pandas()
            except (OSError, ValueError, pa.ArrowException):
                # A partial or corrupt artifact can be rebuilt from the authoritative CSVs.
                pass
            else:
                _verify_source(signature)
                return result

        result = load_prices()
        _verify_source(signature)
        table = pa.Table.from_pandas(result, preserve_index=True)
        table = table.replace_schema_metadata({**table.schema.metadata, b"radar_manifest": manifest_bytes})
        fd, temporary = tempfile.mkstemp(dir=directory, suffix=".parquet")
        os.close(fd)
        try:
            pq.write_table(table, temporary, write_page_checksum=True)
            _verify_source(signature)
            os.replace(temporary, destination)
        finally:
            with suppress(FileNotFoundError):
                os.unlink(temporary)
        return result


def _verify_source(signature):
    if _signature(_price_files()) != signature:
        raise RuntimeError("Price sources changed during this run. Retry on a stable snapshot.")


def pack_tier_inputs(frames):
    """Gather eligible cells in original date/code order, or use Pandas for other layouts."""
    price, count = frames["c"], frames["n60"]
    if (not len(price) or not len(price.columns) or price.index.nlevels != 1
            or price.columns.nlevels != 1 or not price.index.is_unique
            or not price.columns.is_unique):
        return None
    values = {}
    for name, frame in frames.items():
        raw = frame.to_numpy(copy=False)
        if (not frame.index.equals(price.index) or not frame.columns.equals(price.columns)
                or raw.dtype.kind not in "fiu" or not (frame.dtypes == raw.dtype).all()):
            return None
        values[name] = raw

    eligible = price.notna().to_numpy() & count.notna().to_numpy() & (values["n60"] >= 55)
    date_indices, code_indices = np.nonzero(eligible)
    index = pd.MultiIndex.from_arrays([price.index.take(date_indices), price.columns.take(code_indices)])
    return pd.DataFrame({name: raw[date_indices, code_indices] for name, raw in values.items()},
                        index=index)


def gather_returns(signals, returns, blocked):
    """Read the original matrix cell for each selected (date, code) without a full stack."""
    if (not returns.index.is_unique or not returns.columns.is_unique
            or not blocked.index.equals(returns.index) or not blocked.columns.equals(returns.columns)
            or not (returns.dtypes == np.dtype("float64")).all()
            or not (blocked.dtypes == np.dtype("bool")).all()):
        return None
    date_indices = returns.index.get_indexer(signals.date)
    code_indices = returns.columns.get_indexer(signals.code)
    if (date_indices < 0).any() or (code_indices < 0).any():
        return None
    result = signals.reset_index(drop=True)
    result["ret"] = returns.to_numpy(copy=False)[date_indices, code_indices]
    result["blk"] = blocked.to_numpy(copy=False)[date_indices, code_indices]
    return result
