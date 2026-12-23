#!/usr/bin/env python3
"""Native ctypes tests for the Vena trace sink."""

import ctypes
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parent
LIBRARY = os.environ.get("TEST_VENA_LIBRARY")
CAP = 4 * 1024 * 1024


def load_library():
    library = ctypes.CDLL(str(LIBRARY))
    trace = library.vena_trace
    trace.argtypes = [
        ctypes.c_char_p,
        ctypes.c_size_t,
        ctypes.c_char_p,
        ctypes.c_size_t,
    ]
    trace.restype = ctypes.c_int32
    return trace


def invoke(trace, directory, payload):
    raw_directory = os.fsencode(directory)
    return trace(raw_directory, len(raw_directory), payload, len(payload))


def logs(directory):
    return list(Path(directory).glob("vena-*.jsonl"))


def case_invalid_path():
    with tempfile.TemporaryDirectory() as temporary:
        trace = load_library()
        regular_file = Path(temporary) / "regular"
        regular_file.write_bytes(b"not a directory")
        for invalid in ("relative", str(Path(temporary) / "missing"), str(regular_file), ""):
            assert invoke(trace, invalid, b"{}") != 0
        raw = os.fsencode(temporary)
        assert trace(None, 0, b"{}", 2) != 0
        assert trace(raw, len(raw), None, 1) != 0
        assert logs(temporary) == []


def case_symlink():
    with tempfile.TemporaryDirectory() as temporary:
        real = Path(temporary) / "real"
        real.mkdir(mode=0o700)
        os.chmod(real, 0o700)
        link = Path(temporary) / "link"
        link.symlink_to(real, target_is_directory=True)
        trace = load_library()
        for suffix in ("", "/", "/.", "/./", "/../real"):
            assert invoke(trace, str(link) + suffix, b"{}") != 0
        assert logs(real) == []


def case_success_and_permissions():
    with tempfile.TemporaryDirectory() as temporary:
        os.chmod(temporary, 0o700)
        trace = load_library()
        old_umask = os.umask(0o777)
        try:
            assert invoke(trace, temporary, b'{"n":1}') == 0
        finally:
            os.umask(old_umask)
        assert invoke(trace, temporary, b'{"n":2}') == 0
        files = logs(temporary)
        assert len(files) == 1
        assert stat.S_IMODE(files[0].stat().st_mode) == 0o600
        assert files[0].read_bytes() == b'{"n":1}\n{"n":2}\n'


def case_directory_permissions():
    with tempfile.TemporaryDirectory() as temporary:
        trace = load_library()
        os.chmod(temporary, 0o755)
        assert invoke(trace, temporary, b"{}") != 0
        assert logs(temporary) == []
        os.chmod(temporary, 0o700)
        assert invoke(trace, temporary, b"{}") == 0
        assert len(logs(temporary)) == 1


def case_record_bound():
    with tempfile.TemporaryDirectory() as temporary:
        trace = load_library()
        payload = b"x" * 4096
        assert invoke(trace, temporary, payload) == 0
        files = logs(temporary)
        assert len(files) == 1
        assert files[0].read_bytes() == payload + b"\n"
        assert invoke(trace, temporary, b"x" * 4097) != 0
        assert files[0].read_bytes() == payload + b"\n"


def case_process_cap():
    with tempfile.TemporaryDirectory() as temporary:
        trace = load_library()
        payload = b"x" * 4095
        for _ in range(CAP // 4096):
            assert invoke(trace, temporary, payload) == 0
        files = logs(temporary)
        assert len(files) == 1
        assert files[0].stat().st_size == CAP
        assert invoke(trace, temporary, b"{}") != 0
        assert files[0].stat().st_size == CAP


def write_child(directory, payload):
    trace = load_library()
    return 0 if invoke(trace, directory, payload.encode()) == 0 else 1


def case_cumulative_file_limit():
    import resource
    with tempfile.TemporaryDirectory() as temporary:
        trace = load_library()
        resource.setrlimit(resource.RLIMIT_FSIZE, (5, 5))
        assert invoke(trace, temporary, b"{}") == 0
        assert invoke(trace, temporary, b"{}") != 0
        assert logs(temporary)[0].read_bytes() == b"{}\n"


def case_process_isolation():
    with tempfile.TemporaryDirectory() as temporary:
        os.chmod(temporary, 0o700)
        for payload in ('{"worker":1}', '{"worker":2}'):
            result = subprocess.run(
                [sys.executable, str(Path(__file__).resolve()), "--write", temporary, payload],
                capture_output=True,
            )
            assert result.returncode == 0, result.stderr.decode()
            assert result.stdout == b""
            assert result.stderr == b""
        files = logs(temporary)
        assert len(files) == 2
        assert len({file.name for file in files}) == 2
        assert sorted(file.read_bytes() for file in files) == [
            b'{"worker":1}\n',
            b'{"worker":2}\n',
        ]


CASES = {
    "cumulative_limit": case_cumulative_file_limit,
    "invalid_path": case_invalid_path,
    "symlink": case_symlink,
    "success_and_permissions": case_success_and_permissions,
    "directory_permissions": case_directory_permissions,
    "record_bound": case_record_bound,
    "process_cap": case_process_cap,
    "process_isolation": case_process_isolation,
}


def main():
    if len(sys.argv) == 4 and sys.argv[1] == "--write":
        return write_child(sys.argv[2], sys.argv[3])
    if len(sys.argv) == 2 and sys.argv[1] in CASES:
        CASES[sys.argv[1]]()
        return 0
    if len(sys.argv) != 1:
        raise SystemExit("usage: python3 trace.py")
    with tempfile.TemporaryDirectory() as tmp:
        lib = Path(tmp) / "trace.dylib"
        subprocess.run(["clang", "-Wall", "-Wextra", "-Werror", "-shared",
                        ROOT.parent / "native/trace.c", "-o", lib], check=True)
        os.environ["TEST_VENA_LIBRARY"] = str(lib)
        return run_cases()


def run_cases():
    for name in CASES:
        result = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), name],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            sys.stderr.write("FAIL " + name + "\n" + result.stdout + result.stderr)
            return 1
    print("PASS " + str(len(CASES)) + " native ctypes cases")
    return 0


if __name__ == "__main__":
    sys.exit(main())
