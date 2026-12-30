"""Compile selected production raid functions against small world doubles."""
from pathlib import Path
import os
import subprocess
import tempfile

RAID = Path(__file__).resolve().parents[2] / "src/modules/PlayerbotV2/Bot/Raid"


def source(name, start, end=None):
    """Select by signature. A function ends at the next unindented closing brace."""
    text = (RAID / name).read_text(encoding="utf-8-sig")
    i = text.index(start)
    j = text.index(end, i) if end else text.index("\n}", i) + 2
    line = text.count("\n", 0, i) + 1
    return f'#line {line} "{name}"\n' + text[i:j] + '\n#line 1 "test.cpp"\n'


GUID = r"""
#pragma once
#include <cstdint>
struct ObjectGuid {
    uint64_t id=0;
    bool IsEmpty() const { return id==0; }
    uint64_t GetCounter() const { return id; }
    bool operator==(ObjectGuid const&) const = default;
    static const ObjectGuid Empty;
};
inline const ObjectGuid ObjectGuid::Empty{};
"""


def run(*units):
    with tempfile.TemporaryDirectory() as scratch:
        tmp = Path(scratch)
        (tmp / "ObjectGuid.h").write_text(GUID, encoding="utf-8")
        files = []
        for n, unit in enumerate(units):
            name = f"test{n}.cpp"
            (tmp / name).write_text(unit, encoding="utf-8")
            files.append(name)
        subprocess.run(["g++", "-std=c++20", "-I", str(RAID), "-I.", *files, "-o", "test"],
                       cwd=tmp, env=dict(os.environ, TMPDIR=scratch), check=True)
        subprocess.run([str(tmp / "test")], cwd=tmp, check=True)
