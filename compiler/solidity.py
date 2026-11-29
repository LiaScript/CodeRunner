'''
Solidity, compiled by forge (Foundry), solc or solcjs.
'''

import re
from typing import List
from compiler.helper import Response, Problem, run_command

# forge reports every step of a build, the user only needs what the compiler has to say
STEPS = re.compile(r"^(Compiling \d+ files .*|Solc \S+ finished .*|Compiler run successful!"
                   r"|No files changed, compilation skipped|Error: Compiler run failed:)\n", re.M)

#   Error (7920): Identifier not found or not unique.        forge, solc
#   DeclarationError: Identifier not found or not unique.    solcjs
#    --> main.sol:7:5:
PROBLEM = re.compile(r"^(\w+)(?: \(\d+\))?: (.*)\n\s*--> ([^:\n]+):(\d+):(\d+):", re.M)

KINDS = {"Warning": "warning", "Info": "info"}


def run(cmd: str, cwd: str) -> Response:
    '''
    Run the compiler with the given command within the current working directory.
    '''

    out = run_command(cmd, cwd)
    message = STEPS.sub("", out.stdout + out.stderr)

    return {
        "ok": getattr(out, "returncode", 1) == 0,
        "message": message,
        "problems": find_problems(message)
    }


def find_problems(output: str) -> List[Problem]:
    '''
    Detect all errors and warnings within the output of the compiler.
    '''

    return [Problem({"file": file,
                     "type": KINDS.get(kind, "error"),
                     "row": int(row) - 1,
                     "col": int(col),
                     "text": text})
            for kind, text, file, row, col in PROBLEM.findall(output)]
