from typing import List
from compiler import ada, c, cobol, dotnet, elixir, ghc, gleam, go, java, mono, python, perl, rust, nasm, nim, solidity
from compiler.helper import Response2, Problem2, run_command, sandboxed


def run(cmd: str, working_directory: str, files: List[str]) -> Response2:
    '''Run a compiler'''

    rslt = None
    sandbox_cmd = sandboxed(cmd)

    if cmd.startswith("gcc ") or cmd.startswith("clang ") or cmd.startswith("g++ ") or cmd.startswith("zig "):
        rslt = c.run(sandbox_cmd, working_directory)

    elif cmd.startswith("v "):
        # will use the v command for compiling
        rslt = c.run(sandbox_cmd, working_directory)
        problems = []

        # ... but will correct the output
        for p in rslt["problems"]:
            p["row"] -= 1

            problems.append(p)

        rslt["problems"] = problems

    elif cmd.startswith("dotnet "):
        rslt = dotnet.run(sandbox_cmd, working_directory)

    elif cmd.startswith("ghc "):
        rslt = ghc.run(sandbox_cmd, working_directory)

    elif cmd.startswith("gleam "):
        rslt = gleam.run(sandbox_cmd, working_directory)

    elif cmd.startswith("gnatmake "):
        rslt = ada.run(sandbox_cmd, working_directory)

    elif cmd.startswith("go "):
        rslt = go.run(sandbox_cmd, working_directory)

    elif cmd.startswith("javac "):
        rslt = java.run(sandbox_cmd, working_directory)

    elif cmd.startswith("mcs "):
        rslt = mono.run(sandbox_cmd, working_directory)

    elif cmd.startswith("elixirc ") or cmd.startswith("mix ") or cmd.startswith("iex ") or cmd.startswith("elixir "):
        rslt = elixir.run(cmd, working_directory)

    elif cmd.startswith("nasm "):
        rslt = nasm.run(sandbox_cmd, working_directory)

    elif cmd.startswith("nim "):
        rslt = nim.run(sandbox_cmd, working_directory)

    elif cmd.startswith("perl "):
        rslt = perl.run(sandbox_cmd, working_directory)

    elif cmd.startswith("python "):
        rslt = python.run(sandbox_cmd, working_directory)

    elif cmd.startswith("rustc "):
        rslt = rust.run(sandbox_cmd, working_directory)

    elif cmd.startswith("cobc "):
        rslt = cobol.run(sandbox_cmd, working_directory)

    elif cmd.startswith("forge ") or cmd.startswith("solc ") or cmd.startswith("solcjs "):
        rslt = solidity.run(sandbox_cmd, working_directory)

    elif cmd.startswith("none"):
        rslt = {"ok": True, "message": "", "problems": []}

    else:
        out = run_command(sandbox_cmd, working_directory)
        rslt = {"ok": not len(out.stderr) > 0,
                "message": out.stdout + out.stderr,
                "problems": []}

    return {"ok": rslt["ok"],
            "uid": None,
            "message": rslt["message"],
            "problems": formatting(files, rslt["problems"])}


def formatting(files: List[str], problems) -> List[List[Problem2]]:
    '''
    Translate the list of problems into a nested list of Problems,
    where problems within a single file are chunked by their order
    in the files list.
    '''

    if len(problems) == 0:
        return []

    rslt: List[List[Problem2]] = [[] for _ in files]

    index = {}

    for (i, file) in enumerate(files):
        index[file] = i

    for prob in problems:
        if prob["file"]  in index:
            rslt[index[prob["file"]]].append(
                {"type": prob["type"],
                "row": prob["row"],
                "col": prob["col"],
                "text": prob["text"]
            })

    return rslt
