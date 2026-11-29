'''
End-to-end tests against a running CodeRunner, using the same message flow as the
@LIA.eval macro in README.md: data -> compile -> exec.

    python3 tests/e2e.py ws://localhost:4000/

Needs `websocket-client`. tests/run.sh runs this against a Docker image, as a non-root
user with HOME=/coderunner, like Heroku does.
'''

import json
import os
import sys
import threading
import time
import uuid

from websocket import create_connection

URL = sys.argv[1] if len(sys.argv) > 1 else "ws://localhost:4000/"


def keep_alive(ws):
    '''
    Ping like the client in README.md does. The Heroku router closes a connection after
    55 s without data, which a slow compilation right after a cold start can exceed.
    '''
    def ping():
        while ws.connected:
            time.sleep(15)
            try:
                ws.send("ping")
            except Exception:
                return

    threading.Thread(target=ping, daemon=True).start()
    return ws


def case(files, compile_cmd, exec_cmd, timeout=180, ws=None):
    '''One run. It uses its own connection, unless one is passed in, which then stays open.'''
    own = ws is None
    ws = ws or keep_alive(create_connection(URL, timeout=timeout))
    uid = uuid.uuid4().hex
    ws.send(json.dumps({"uid": uid, "data": files}))
    assert json.loads(ws.recv())["service"] == "data"
    ws.send(json.dumps({"uid": uid, "compile": compile_cmd}))
    comp = json.loads(ws.recv())
    out, stop = "", None
    while comp["service"] == "stdout":  # "the server is busy", when the run has to wait
        out += comp["data"]
        comp = json.loads(ws.recv())
    if comp["ok"]:
        ws.send(json.dumps({"uid": uid, "exec": exec_cmd, "filter": None}))
        while True:
            msg = json.loads(ws.recv())
            if msg["service"] == "stdout":
                out += msg["data"]
            elif msg["service"] == "stop":
                stop = msg
                break
    if own:
        ws.close()
    return comp, out, stop


fails = []


def check(name, cond, info):
    print(("PASS " if cond else "FAIL ") + name, flush=True)
    if not cond:
        print("   ", json.dumps(info)[:1500])
        fails.append(name)


def hello(name, files, compile_cmd, exec_cmd, expect, forbid=None):
    '''Compile and run, the output has to contain `expect` and must not contain `forbid`.'''
    comp, out, _ = case(files, compile_cmd, exec_cmd)
    check(name, comp["ok"] and expect in out and not (forbid and forbid in out), [comp, out[-1500:]])


# Compilers with their own error parsing (compiler/*.py), all run in the sandbox now
hello("c", [["main.c", '#include <stdio.h>\nint main(void){ printf("c ok\\n"); return 0; }']],
      "gcc -Wall main.c -o a.out", "./a.out", "c ok")
hello("cpp", [["main.cpp", '#include <iostream>\nint main(){ std::cout << "cpp ok" << std::endl; }']],
      "g++ main.cpp -o a.out", "./a.out", "cpp ok")
hello("zig", [["main.zig", 'const std = @import("std");\npub fn main() void { std.debug.print("zig ok\\n", .{}); }']],
      "zig build-exe ./main.zig -O ReleaseSmall", "./main", "zig ok")
hello("v", [["main.v", "import math\nfn main() {\n  println('v ${math.sqrt(16)}')\n}"]],
      "v main.v", "./main", "v 4")
hello("rust", [["main.rs", 'fn main() { println!("rust ok"); }']], "rustc main.rs", "./main", "rust ok")
hello("go", [["main.go", 'package main\nimport "fmt"\nfunc main() { fmt.Println("go ok") }']],
      "go build main.go", "./main", "go ok")
hello("haskell", [["main.hs", 'main = putStrLn "haskell ok"']], "ghc -dynamic main.hs -o main", "./main", "haskell ok")
hello("haskell, older template", [["main.hs", 'main = putStrLn "haskell ok"']], "ghc main.hs -o main", "./main", "haskell ok")
hello("scala", [["HelloWorld.scala", 'object HelloWorld { def main(a: Array[String]): Unit = println("scala ok") }']],
      "scalac HelloWorld.scala", "scala HelloWorld", "scala ok")
hello("java", [["Main.java", 'public class Main { public static void main(String[] a) { System.out.println("java ok"); } }']],
      "javac Main.java", "java Main", "java ok")
hello("cobol", [["main.cob", 'IDENTIFICATION DIVISION.\nPROGRAM-ID. MAIN.\nPROCEDURE DIVISION.\n    DISPLAY "cobol ok".\n    STOP RUN.']],
      "cobc -x --free main.cob", "./main", "cobol ok")
hello("ada", [["main.ada", 'with Ada.Text_IO;\nprocedure Main is\nbegin\n   Ada.Text_IO.Put_Line ("ada ok");\nend Main;']],
      "gnatmake main.ada", "./main", "ada ok")
hello("perl",[["main.pl", 'print "perl ok\\n";']], "perl -c main.pl", "perl main.pl", "perl ok")
hello("mono", [["main.cs", 'class P { static void Main() { System.Console.WriteLine("mono ok"); } }']],
      "mcs main.cs", "mono main.exe", "mono ok")
hello("nasm (compile with &&)", [["main.asm", 'global _start\nsection .text\n_start:\n  mov rax, 1\n  mov rdi, 1\n  mov rsi, msg\n  mov rdx, 8\n  syscall\n  mov rax, 60\n  xor rdi, rdi\n  syscall\nsection .data\nmsg: db "nasm ok", 10']],
      "nasm -felf64 main.asm && ld main.o", "./a.out", "nasm ok")
hello("nim", [["main.nim", 'import strutils\necho "nim ", "x".repeat(3)']], "nim c main.nim", "./main", "nim xxx")
hello("python2", [["main.py", 'print "python2 ok"']], "python2.7 -m compileall .", "python2.7 main.pyc", "python2 ok")
# The templates start the built program directly. Courses with an older copy of the
# template still send net8.0 projects and `dotnet run`.
CSPROJ = '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType><TargetFramework>%s</TargetFramework><ImplicitUsings>enable</ImplicitUsings><Nullable>enable</Nullable></PropertyGroup></Project>'
FSPROJ = '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType><TargetFramework>%s</TargetFramework></PropertyGroup><ItemGroup><Compile Include="Program.fs" /></ItemGroup></Project>'

for framework, start in (("net10.0", "dotnet bin/Debug/net10.0/project.dll"), ("net8.0", "dotnet run")):
    hello("dotnet c# " + framework, [["Program.cs", 'Console.WriteLine("dotnet ok");'], ["project.csproj", CSPROJ % framework]],
          "dotnet build -nologo", start, "dotnet ok")
    hello("dotnet f# " + framework, [["Program.fs", 'printfn "fsharp ok"'], ["project.fsproj", FSPROJ % framework]],
          "dotnet build -nologo", start, "fsharp ok")

c, o, _ = case([["Program.cs", 'Console.WriteLine("ok");\nint x = "text";'], ["project.csproj", CSPROJ % "net10.0"]],
               "dotnet build -nologo", "dotnet bin/Debug/net10.0/project.dll")
check("dotnet error stops the run and is annotated", not c["ok"] and len(c["problems"]) == 2
      and any(p["type"] == "error" and p["row"] == 1 and "CS0029" in p["text"] for p in c["problems"][0]), c)
hello("q#", [["main.qs", 'operation Main() : Int {\n    Message("qsharp ok");\n    return 6 * 7;\n}']],
      "none", "qsharp main.qs", "qsharp ok")



def shell(name, files, exec_cmd, line, expect):
    '''Start an interactive program, send one line to it and wait for the answer.'''
    ws = create_connection(URL, timeout=20)
    uid = uuid.uuid4().hex
    ws.send(json.dumps({"uid": uid, "data": files}))
    ws.recv()
    ws.send(json.dumps({"uid": uid, "exec": exec_cmd, "filter": None}))
    out, sent = "", False
    try:
        while expect not in out:
            msg = json.loads(ws.recv())
            if msg["service"] == "stop":
                break
            out += msg.get("data", "")
            if not sent and "started" in out:
                ws.send(json.dumps({"uid": uid, "stdin": line + "\n"}))
                sent = True
    except Exception:
        pass
    ws.close()
    check(name, expect in out, out[-600:])


# Interactive shells: the file prints "started", then the shell has to answer the input
shell("python3 shell", [["main.py", 'print("started")']], "python3 -i main.py", "print(6 * 7)", "42")
shell("ruby shell", [["main.rb", 'puts "started"']], "irb --nomultiline -r ./main.rb", "puts 6 * 7", "42")
shell("coq shell", [["file.v", "Definition started := 1.\nPrint started."]], "coqtop -lv file.v", "Eval compute in 6 * 7.", "42")

# Generic compile path and interpreters
hello("kotlin", [["main.kt", 'fun main() { println("kotlin ok") }']],
      "kotlinc main.kt -include-runtime -d main.jar", "java -jar main.jar", "kotlin ok")
hello("julia (no re-install)", [["main.jl", 'println("julia ", 1 + 2)']], "none", "julia main.jl", "julia 3", forbid="Installing")
hello("clojure (no download)", [["main.clj", '(println "clojure ok")']], "none", "clojure -M main.clj", "clojure ok", forbid="Downloading")
hello("elixir", [["main.exs", 'IO.puts "elixir ok"']], "none", "elixir main.exs", "elixir ok")
# erlang:halt() ends at once, init:stop() of older templates takes a second
for end in ("erlang halt", "init stop"):
    hello("erlang, ends with " + end, [["hello.erl", '-module(hello).\n-export([hello/0]).\nhello() -> io:format("erlang ok~n").']],
          "erlc hello.erl", "erl -noshell -s hello hello -s " + end, "erlang ok")
hello("selectscript", [["main.s2", 'print("selectscript ok");']], "none", "S2c -x main.s2", "selectscript ok")
c, o, _ = case([["main.kt", 'fun main() { println(missing) }']], "kotlinc main.kt -include-runtime -d main.jar", "java -jar main.jar")
check("kotlin error stops the run", not c["ok"] and "unresolved reference" in c["message"], c)

# Solidity: Foundry runs the contract Main. Older copies of the template only compile with solcjs.
SOL = 'pragma solidity ^0.8.0;\nimport "forge-std/console.sol";\ncontract Main {\n    function run() public {\n        %s\n    }\n}'
hello("solidity, older template", [["Hello.sol", "pragma solidity ^0.8.0;\ncontract Hello { string public message; }"]],
      "solcjs --abi Hello.sol", "python3 -mjson.tool Hello_sol_Hello.abi", '"message"')
hello("solidity", [["main.sol", SOL % 'console.log("forge", uint256(6) * 7);']],
      "forge build main.sol", "forge script main.sol --tc Main", "forge 42", forbid="Compiling")  # no spinner
hello("solidity: a failed require ends the run with its reason", [["main.sol", SOL % 'require(block.number > 5, "too early");']],
      "forge build main.sol", "forge script main.sol --tc Main", "too early")
c, o, _ = case([["main.sol", SOL % "strin x;"]], "forge build main.sol", "forge script main.sol --tc Main")
check("solidity error stops the run and is annotated", not c["ok"] and c["problems"] and c["problems"][0][0]["row"] == 4, c)

# Nim keeps its cache by the name of the source file, which is main.nim for everybody,
# forge a cache of signatures in $HOME. Users who compile at the same moment have to get
# their own program all the same.
for name, file, source, compile_cmd, exec_cmd in (
        ("nim", "main.nim", 'proc who(): string = "program of user %d"\necho who()', "nim c main.nim", "./main"),
        ("forge", "main.sol", SOL % 'console.log("program of user %d");', "forge build main.sol", "forge script main.sol --tc Main")):
    programs = {}

    def user_run(user):
        programs[user] = case([[file, source % user]], compile_cmd, exec_cmd)

    threads = [threading.Thread(target=user_run, args=(user,)) for user in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    check(name + ": users at the same moment get their own program",
          all(user in programs and programs[user][0]["ok"] and "program of user %d" % user in programs[user][1] for user in range(8)),
          [[c["ok"], o[-60:]] for c, o, _ in programs.values()])
hello("apl", [["main.apl", "⎕←+/⍳10\n"]], "none", "dyalog -script main.apl", "55")
hello("python opencv (contrib)", [["main.py", "import cv2\nprint('cv2', hasattr(cv2, 'xfeatures2d'))"]],
      "none", "python3 main.py", "cv2 True")

pascal = "program p;\nuses SysUtils, Classes, StrUtils, Math;\nvar L: TStringList;\nbegin\n  L := TStringList.Create;\n  L.Add('pas');\n  WriteLn(Format('%s %d', [L[0], Round(Power(2, 3))]));\n  L.Free;\nend."
hello("pascal/delphi", [["main.pas", pascal]], "fpc main.pas", "./main", "pas 8")
hello("pascal fcl/net/db units", [["main.pas", "{$mode delphi}\nprogram p;\nuses fphttpclient, sqldb, fpjson;\nbegin\n  WriteLn('units ok');\nend."]],
      "fpc main.pas", "./main", "units ok")

# Gleam (PR #5) and per-file problem lists (PR #4)
G = ("gleam build --no-print-progress", "gleam run --no-print-progress")
hello("gleam", [["src/main.gleam", 'import gleam/io\nimport greeting\npub fn main() {\n  io.println(greeting.hello("Gleam"))\n}'],
                ["src/greeting.gleam", 'pub fn hello(n: String) -> String {\n  "Hello, " <> n <> "!"\n}']], *G, "Hello, Gleam!")

c, o, _ = case([["src/main.gleam", 'import gleam/io\nimport greeting\npub fn main() {\n  io.println(greeting.hello("x"))\n}'],
                ["src/greeting.gleam", 'pub fn hello(n: String) -> String {\n  1\n}']], *G)
check("gleam error annotated in its own file",
      not c["ok"] and len(c["problems"]) == 2 and c["problems"][0] == []
      and any(p["type"] == "error" and p["row"] == 1 for p in c["problems"][1]), c)

c, o, _ = case([["main.c", '#include "b.h"\nint main(void){ int unused; return f(); }'],
                ["b.h", 'int f(void){ return x; }']], "gcc -Wall main.c -o a.out", "./a.out")
check("c problems per file", not c["ok"] and len(c["problems"]) == 2
      and all(p["type"] == "warning" for p in c["problems"][0])
      and any(p["type"] == "error" for p in c["problems"][1]), c)

# Manim with LaTeX (PR #3)
manim = 'from manim import *\nclass S(Scene):\n    def construct(self):\n        self.add(MathTex(r"\\int_0^1 x^2\\,dx"))\n'
c, o, s = case([["main.py", manim]], "none", "manim -ql -s --format png main.py S", timeout=300)
check("manim MathTex", s and not s.get("error") and "rror" not in o[-500:], o[-1500:])

# versions service (issue #6), answered without a project
ws = create_connection(URL, timeout=60)
ws.send(json.dumps({"uid": "versions", "versions": True}))
v = json.loads(ws.recv())
ws.close()
check("versions service", v["service"] == "versions" and v["ok"]
      and all(v["data"].get(k, {}).get("version") for k in ("c", "python3", "java", "gleam", "nim", "julia")), v)

# Returned files are limited in size, a larger one is named in the error instead
c, o, s = case([["a.sh", "head -c 11M /dev/zero > big.png\nprintf '<svg xmlns=\"http://www.w3.org/2000/svg\"/>' > small.svg"]],
               "none", "sh a.sh")
check("large output file is skipped", s and [i["file"] for i in s.get("images", [])] == ["small.svg"]
      and "big.png" in s.get("error", ""), {k: v for k, v in (s or {}).items() if k != "images"})


def answers(ws):
    '''The connection still works: the versions service answers on it.'''
    try:
        ws.send(json.dumps({"uid": "versions", "versions": True}))
        while json.loads(ws.recv())["service"] != "versions":
            pass
        return True
    except Exception:
        return False


# Faulty messages do not end the connection
for name, message in (("invalid JSON", "this is not json"),
                      ("stop before exec", json.dumps({"uid": "a", "stop": True})),
                      ("stdin before exec", json.dumps({"uid": "b", "stdin": "x"})),
                      ("exec without filter", json.dumps({"uid": "c", "exec": "true"}))):
    ws = create_connection(URL, timeout=60)
    ws.send(message)
    check("connection survives " + name, answers(ws), name)
    ws.close()

# File names outside of the project folder are rejected with an error
for name in ("../outside.txt", "/tmp/outside.txt"):
    ws = create_connection(URL, timeout=60)
    ws.send(json.dumps({"uid": "d", "data": [[name, "x"]]}))
    msg = json.loads(ws.recv())
    check("rejects file name " + name, msg["service"] == "stop" and not msg["ok"]
          and "outside" in msg.get("error", "") and answers(ws), msg)
    ws.close()

# A run is locked into its folder (jail.py): the folder of another run, the code of the
# server and the server itself are out of reach. /tmp stays a place for all.
LOCKED = '''import ctypes, os

def tried(action):
    try:
        action()
        return "yes"
    except OSError:
        return "no"

print("landlock:%%d" %% ctypes.CDLL(None).syscall(444, None, 0, 1),
      "own:" + tried(lambda: open("own.txt", "w").close()),
      "list:" + tried(lambda: os.listdir("..")),
      "read:" + tried(lambda: open("%s/secret.txt").close()),
      "code:" + tried(lambda: open("/coderunner/server.py", "a").close()),
      "tmp:" + tried(lambda: os.remove(open("/tmp/lock-%%d" %% os.getpid(), "w").name)),
      "signal:" + tried(lambda: os.kill(os.getppid(), 0)))  # the parent is `timeout`, outside of the lock
'''
ws = create_connection(URL, timeout=60)
ws.send(json.dumps({"uid": "v", "data": [["main.py", 'import os, time\nopen("secret.txt", "w").close()\nprint(os.getcwd(), flush=True)\ntime.sleep(60)']]}))
ws.recv()
ws.send(json.dumps({"uid": "v", "exec": "python3 main.py", "filter": None}))
folder = json.loads(ws.recv())["data"].strip()
locked = dict(item.split(":") for item in case([["main.py", LOCKED % folder]], "none", "python3 main.py")[1].split())
ws.close()
version = int(locked.pop("landlock", 0))
check("a run is locked into its folder", version > 0 and folder.startswith("/") and locked == dict(
    own="yes", list="no", read="no", code="no", tmp="yes", signal="no" if version >= 6 else "yes"), [version, folder, locked])
if 0 < version < 6:
    print("     Landlock %d: signals to the server are not limited on this host, that needs Linux 6.12" % version)

# A program in an endless print loop is stopped at the output limit
c, o, s = case([["a.sh", "yes 0123456789012345678901234567890123456789"]], "none", "sh a.sh", timeout=60)
check("output limit stops the program", s and "printed more than" in s.get("error", "") and len(o) < 4 * 2**20,
      [len(o), s])


# A process that waits under a name of its own. Another run finds it by that name: the
# command line of a process outside of its lock is closed to a run.
NAMED = ["named.py", "import ctypes, sys, time\nctypes.CDLL(None).prctl(15, sys.argv[1].encode())\ntime.sleep(100000)"]


def running(seconds):
    '''Number of processes with the name `sleep<seconds>` on the server, seen from a new run.'''
    # without those that were killed and wait for their parent to collect them (state Z)
    code = """import glob
n = 0
for name in glob.glob('/proc/[0-9]*/stat'):
    try:
        text = open(name).read()
        n += '(sleep%s)' in text and text.rsplit(')', 1)[1].split()[0] != 'Z'
    except OSError:
        pass
print(n)""" % seconds
    return case([["main.py", code]], "none", "python3 main.py")[1].strip()


# A finished run leaves neither its folder nor detached processes behind,
# also while the connection stays open (one page, many runs)
ws = create_connection(URL, timeout=60)
folder = case([["a.sh", "setsid python3 named.py sleep98765 &\nsleep 0.5\npwd"], NAMED], "none", "sh a.sh", ws=ws)[1].strip()
state = case([["a.sh", "test -d %s && echo exists || echo gone" % folder]], "none", "sh a.sh", ws=ws)[1].strip()
check("folder of a finished run is removed", folder.startswith("/") and state == "gone", [folder, state])
check("detached process of a finished run is killed", running("98765") == "0", "")
ws.close()


# The same after a stop by the user
ws = create_connection(URL, timeout=60)
ws.send(json.dumps({"uid": "e", "data": [["a.sh", "setsid python3 named.py sleep98764 &\nsleep 0.5\necho started\nsleep 100"], NAMED]}))
ws.recv()
ws.send(json.dumps({"uid": "e", "exec": "sh a.sh", "filter": None}))
while "started" not in json.loads(ws.recv()).get("data", ""):
    pass
alive = running("98764")
ws.send(json.dumps({"uid": "e", "stop": True}))
while json.loads(ws.recv())["service"] != "stop":
    pass
check("processes of a stopped run are killed", alive == "1" and running("98764") == "0" and answers(ws), alive)
ws.close()

# A message larger than the limit closes the connection, the server keeps running
ws = create_connection(URL, timeout=60)
try:
    ws.send(json.dumps({"uid": "f", "data": [["big.txt", "x" * (5 * 2**20)]]}))
    refused = not ws.recv()
except Exception:
    refused = True
check("oversized message is refused", refused and answers(create_connection(URL, timeout=60)), "")

# A client may only have a limited number of runs, running or waiting
ws = create_connection(URL, timeout=60)
for i in range(21):
    ws.send(json.dumps({"uid": "many%d" % i, "data": [["a.sh", "true"]]}))
replies = [json.loads(ws.recv()) for i in range(21)]
check("limit of runs per connection", [r["service"] for r in replies] == ["data"] * 20 + ["stop"]
      and "too many runs" in replies[-1].get("error", ""), replies[-1])
ws.close()


def client(url, runs, events):
    '''One connection that starts all `runs` ({name: script}) at once and follows them to their end.'''
    ws = create_connection(url, timeout=60)
    names = {}
    for name, script in runs.items():
        uid = uuid.uuid4().hex
        names[uid] = name
        ws.send(json.dumps({"uid": uid, "data": [["a.sh", script]]}))
    while names:
        msg = json.loads(ws.recv())
        name = names.get(msg["uid"])
        if name is None:
            events.append((msg["uid"], "unexpected", msg["service"]))  # a run got a second stop
        elif msg["service"] == "data":
            ws.send(json.dumps({"uid": msg["uid"], "compile": "none"}))
        elif msg["service"] == "compile":
            ws.send(json.dumps({"uid": msg["uid"], "exec": "sh a.sh", "filter": None}))
        elif msg["service"] == "stdout":
            events.append((name, "out", msg["data"]))
        elif msg["service"] == "stop":
            events.append((name, "stop", msg.get("error", "")))
            del names[msg["uid"]]
    ws.close()


def together(url, *clients):
    '''Run clients ({name: script}) on connections of their own, each 0.5 s after the one before.'''
    events, threads = [], []
    for runs in clients:
        threads.append(threading.Thread(target=client, args=(url, runs, events)))
        threads[-1].start()
        time.sleep(0.5)
    for thread in threads:
        thread.join(90)
    return events


# The queue: a server with two slots (tests/run.sh), skipped against any other server
QUEUE_URL = os.environ.get("QUEUE_URL")

if QUEUE_URL:
    # six runs of one client must not hold up the single run of a second client
    events = together(QUEUE_URL, {"a%d" % i: "sleep 1\necho done" for i in range(1, 7)}, {"b1": "echo done"})
    stops = [name for name, kind, _ in events if kind == "stop"]
    check("queue: all runs finish", sorted(stops) == ["a1", "a2", "a3", "a4", "a5", "a6", "b1"], stops)
    check("queue: clients take turns", "b1" in stops[:4], stops)
    check("queue: waiting runs are told", any(kind == "out" and "server is busy" in text for _, kind, text in events),
          [e for e in events if e[1] == "out"][:3])

    # two idle runs hold both slots: the one that is idle longest makes room after the idle limit
    events = together(QUEUE_URL, {"idle": "cat", "sleeper": "sleep 8"}, {"late": "echo done"})
    errors = {name: text for name, kind, text in events if kind == "stop"}
    check("queue: idle run makes room", not any(kind == "unexpected" for _, kind, _ in events)
          and "without input or output" in errors.get("idle", "")
          and errors.get("late") == "" and errors.get("sleeper") == ""
          and any(name == "late" and "done" in text for name, kind, text in events if kind == "out"), events)

# The weights: a server with 300 MB (tests/run.sh), of which 255 MB are for runs
MEMORY_URL = os.environ.get("MEMORY_URL")

if MEMORY_URL:
    # A program without a weight counts 64 MB when it starts, so the fourth one has to
    # wait. After 3 s the others are measured, a `sleep` needs next to nothing, and it
    # starts although all of them still run. By slots alone it would take 16 s.
    start = time.time()
    events = together(MEMORY_URL, *[{"m%d" % i: "sleep 8\necho done"} for i in range(1, 5)])
    errors = {name: text for name, kind, text in events if kind == "stop"}
    check("weights: runs are admitted by estimated, then by measured memory",
          errors == {"m1": "", "m2": "", "m3": "", "m4": ""} and time.time() - start < 15
          and any(name == "m4" and "server is busy" in text for name, kind, text in events if kind == "out"),
          [time.time() - start, events])


print("\nFAILED:", fails if fails else "none")
sys.exit(1 if fails else 0)
