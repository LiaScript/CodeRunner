import os
import re
from typing import List

from compiler.helper import Response, Problem, run_command

# /tmp/tmpab12cd/Program.cs(1,9): error CS0029: Cannot implicitly convert ... [/tmp/tmpab12cd/project.csproj]
PATTERN = re.compile(r"^\s*(.+?)\((\d+),(\d+)\): (error|warning) (.+?)(?: \[[^\]]*\])?$", re.MULTILINE)


def run(cmd: str, cwd: str) -> Response:
    '''
    Run the dotnet compiler with the given command within the current working directory.
    '''

    out = run_command(cmd, cwd)

    output = out.stdout + out.stderr
    problems = find_all(output, cwd)
    errors = [p for p in problems if p["type"] == "error"]

    return {
        # a failed build has to stop the run: the program is started directly, not by
        # `dotnet run`, which would build again and show the errors
        "ok": len(errors) == 0 and getattr(out, "returncode", 1) == 0,
        "message": output,
        "problems": problems
    }


def relative(path: str, cwd: str) -> str:
    '''MSBuild prints absolute paths, CodeRunner identifies files by the name that was sent.'''

    for base in (cwd, os.path.realpath(cwd)):
        if path.startswith(base.rstrip("/") + "/"):
            return os.path.relpath(path, base)

    return path


def find_all(output: str, cwd: str) -> List[Problem]:
    '''Detect all errors and warnings within the output, MSBuild prints each of them twice.'''

    result, seen = [], set()

    for file, row, col, kind, msg in PATTERN.findall(output):
        if (file, row, col, msg) in seen:
            continue

        seen.add((file, row, col, msg))
        result.append(Problem({"file": relative(file.strip(), cwd),
                               "type": kind,
                               "row": int(row) - 1,
                               "col": int(col),
                               "text": msg.strip()}))

    return result
