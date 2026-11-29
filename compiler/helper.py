'''
Custom Helper functions and response and problem types...
'''

import os
import re
import shlex
import subprocess
import sys
from typing import Tuple, List, Any, TypedDict


prefix = "firejail --noroot --private --quiet --cpu=1 --nonewprivs --nogroups --nice=19 --hostname=host --net=none --no3d --nosound --x11=none --rlimit-cpu=1 -- timeout -k 5 300 "

# Every command starts through jail.py, which locks it into the folder of its run.
# -I: neither that folder nor PYTHON* variables may provide the modules jail.py imports.
# shortcut: 13 ms of Python start per command, upgrade to a C program if that matters
jailed = "%s -I -S %s " % (shlex.quote(sys.executable), shlex.quote(
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "jail.py")))
prefix += jailed


def sandboxed(cmd: str) -> str:
    '''
    Wrap a whole command line in the sandbox. Without `sh -c`, the shell would
    only sandbox the part before the first `;`, `&&` or `|`.
    '''

    return prefix + "sh -c " + shlex.quote(cmd)


Problem = TypedDict("Problem", {"file": str,
                                "type": str,
                                "row": int,
                                "col": int,
                                "text": str})


Response = TypedDict("Response", {"ok": bool,
                                  "message": str,
                                  "problems": List[Problem]})


Problem2 = TypedDict("Problem2", {"type": str,
                                  "row": int,
                                  "col": int,
                                  "text": str
                                  })


Response2 = TypedDict("Response2", {"ok": bool,
                                    "message": str,
                                    "uid": str | None,
                                    "problems": List[List[Problem2]]
                                    })


class OutputDummy(object):
    '''
    A dummy class to provide and output if subprocess.run fails...
    '''

    def __init__(self, error: str):
        self.error = error

    def stdout(self):
        '''Empty stdout output.'''
        return ""

    def stderr(self):
        '''Return the error message.'''
        return self.error


def run_command(cmd: str, cwd: str) -> Any:
    '''
    Run an arbitrary command within the current working directory.
    '''

    try:
        out = subprocess.run(cmd,
                             cwd=cwd,
                             capture_output=True,
                             text=True,
                             shell=True)
    except Exception as error:
        out = OutputDummy(str(error))

    return out


def c_like_find_all(kind: str, pattern: str, output: str) -> List[Problem]:
    '''
    Detect all occurrences of pattern within an output-string.
    '''

    return c_like_formatting(re.findall("\\.?/?([^:\\s]+):(\\d+):(\\d+)"
                                        + pattern +
                                        " ([^\n]+)", output), kind)


def c_like_formatting(problems: List[Tuple[str, str, str, str]], kind: str) -> List[Problem]:
    '''
    Turn a list of strings into a predefined format of type problem, which is used by the
    remote editor to display errors.
    '''

    result = []

    for (file, row, col, msg) in problems:
        result.append(Problem({"file": file,
                               "type": kind,
                               "row": int(row) - 1,
                               "col": int(col),
                               "text": msg}))

    return result


ansi_escape = re.compile(r'(\x9B|\x1B\[)[0-?]*[ -\/]*[@-~]')


def escape_ansi(line):
    '''
    Remove ansi escape chars
    '''
    try:
        return ansi_escape.sub('', line)
    except Exception as _:
        return line
