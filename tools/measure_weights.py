#!/usr/bin/env python3
'''
Measure the memory every example of README.md needs, to fill WEIGHTS in weights.py.

Run it inside the image, with the memory and the CPUs of the production server, because
runtimes like the JVM and .NET size themselves by what they find:

    docker run --rm --memory=512m --memory-swap=1024m --cpus=8 \\
        -v "$PWD/tools:/coderunner/tools:ro" -v "$PWD/weights.py:/coderunner/weights.py:ro" \\
        --entrypoint sh <image> -c 'useradd -d /coderunner dyno; chown -R dyno /coderunner 2>/dev/null;
            su dyno -s /bin/sh -c "HOME=/coderunner python3 tools/measure_weights.py"'

Every example runs twice, the second (warm) run counts: compile step and execution are
measured on their own. The memory of a step is the larger of two values: the peak of
the memory of all processes (PSS, sampled) over the level before the step, which covers
tools that start several processes, and the peak of its largest process as the kernel
reports it, which covers programs that end before a sample is taken. The table at the
end has 25 % on top and is rounded up to 4 MB.
'''

import glob
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from compiler import gleam  # noqa: E402
from weights import programs  # noqa: E402

README = sys.argv[1] if len(sys.argv) > 1 else "README.md"

# --- the examples of README.md, as the @LIA macros would send them ------------------------
text = open(README, encoding="utf8").read()
header, body = text.split("-->", 1)

single = dict(re.findall(r"^@LIA\.(\w+):\s+(.+)$", header, re.M))
block = {}
for name, content in re.findall(r"^@LIA\.(\w+)\n(.*?)^@end", header, re.M | re.S):
    xml = re.search(r"^```[^\n]*\n(.*?)^```", content, re.M | re.S)
    line = re.search(r"^@LIA\.eval\(.*$", content, re.M)
    if xml and line:
        block[name] = (xml.group(1), line.group(0))


def split_args(args):
    out, cur, tick = [], "", False
    for char in args:
        if char == "`":
            tick = not tick
        if char == "," and not tick:
            out.append(cur.strip())
            cur = ""
        else:
            cur += char
    if cur.strip():
        out.append(cur.strip())
    return [a.strip("`") if a.startswith("`") else a for a in out]


def resolve(call, extra=None):
    '''Turn a macro call into (file names, compile command, exec command, extra file).'''
    match = re.match(r"@LIA\.(\w+)(?:\((.*)\))?\s*$", call.strip(), re.S)
    name, args = match.group(1), split_args(match.group(2) or "")
    if name in ("eval", "evalWithDebug"):
        return json.loads(args[0]), args[1], args[2], extra
    if name in block:
        return resolve(block[name][1], block[name][0])
    definition = single[name]
    for i, arg in enumerate(args):
        definition = definition.replace("@%d" % i, arg)
    return resolve(definition, extra)


lines = body[body.index("\n## Languages"):body.index("\n## `@LIA.evalWithDebug`")].split("\n")
examples, section, blocks, i = [], "", [], 0
while i < len(lines):
    line = lines[i]
    fence = re.match(r"^(`{3,})", line)
    if line.startswith("### "):
        section, blocks = line[4:].split(" : ")[0].strip(), []
    elif fence:
        j = i + 1
        while j < len(lines) and lines[j].rstrip() != fence.group(1):
            j += 1
        blocks.append("\n".join(lines[i + 1:j]))
        i = j
    elif line.startswith("@LIA.") and blocks:
        examples.append((section, line.strip(), blocks))
        blocks = []
    else:
        blocks = []
    i += 1


# --- measuring ------------------------------------------------------------------------------
# The kernel counts the memory of the starting process for a child until it calls exec.
# Started from Python every program would seem to need at least 17 MB, so a tiny C
# program starts the command and reports the peak of its largest process in KB.
LAUNCHER = os.path.join(tempfile.mkdtemp(), "launcher")
subprocess.run(["gcc", "-O1", "-x", "c", "-", "-o", LAUNCHER], check=True, text=True, input='''
#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/resource.h>
#include <sys/wait.h>
int main(int argc, char **argv) {
    pid_t pid = fork();
    if (pid == 0) {
        int null = open("/dev/null", O_RDWR);
        dup2(null, 0); dup2(null, 1); dup2(null, 2);
        execl("/bin/sh", "sh", "-c", argv[1], (char *) 0);
        _exit(127);
    }
    struct rusage usage;
    wait4(pid, 0, 0, &usage);
    printf("%ld", usage.ru_maxrss);
    return 0;
}
''')


def memory() -> float:
    '''Memory of all processes in MB, shared pages counted once (PSS).'''
    total = 0
    for name in glob.glob("/proc/[0-9]*/smaps_rollup"):
        try:
            with open(name, encoding="utf8") as file:
                for line in file:
                    if line.startswith("Pss:"):
                        total += int(line.split()[1])
                        break
        except OSError:
            pass
    return total / 1024


def measure(command: str, cwd: str, timeout: float):
    '''Peak of the memory over the level before the command, and its run time.'''
    base = min(memory() for _ in range(3))
    peak, done = [base], threading.Event()

    def sample():
        while not done.is_set():
            peak[0] = max(peak[0], memory())
            time.sleep(0.02)

    sampler = threading.Thread(target=sample)
    sampler.start()
    start = time.time()
    # stdin is closed: a program that waits for input ends, a shell ends after its start
    process = subprocess.Popen([LAUNCHER, command], cwd=cwd, stdout=subprocess.PIPE, text=True, start_new_session=True)
    timer = threading.Timer(timeout, lambda: os.killpg(process.pid, signal.SIGKILL))
    timer.start()
    largest = int(process.communicate()[0] or 0) / 1024  # nothing after a timeout, the samples count then
    timer.cancel()
    seconds = time.time() - start
    done.set()
    sampler.join()
    return max(peak[0] - base, largest), seconds


results = {}  # (section, call) -> measurements of the last round

for round_ in (1, 2):
    for section, call, blocks in examples:
        try:
            names, compile_cmd, exec_cmd, extra = resolve(call)
        except Exception as error:
            print("skipped %s %s: %s" % (section, call, error), file=sys.stderr)
            continue

        folder = tempfile.mkdtemp()
        contents = blocks + ([extra] if extra is not None else [])
        for k, name in enumerate(names):
            if k < len(contents):
                path = os.path.join(folder, name)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf8") as file:
                    file.write(contents[k] + "\n")

        entry = {"compile": compile_cmd, "exec": exec_cmd, "compile_mb": 0.0, "compile_s": 0.0}
        if not compile_cmd.startswith("none"):
            if compile_cmd.startswith("gleam "):
                gleam.prepare(folder)
            entry["compile_mb"], entry["compile_s"] = measure(compile_cmd, folder, 120)
        entry["exec_mb"], entry["exec_s"] = measure(exec_cmd, folder, 20)
        results[(section, call)] = entry

        subprocess.run("pkill -9 -f %s" % folder, shell=True)  # whatever a timeout left behind
        shutil.rmtree(folder, ignore_errors=True)
        print("round %d  %-18s %-28s compile %4.0f MB %5.1f s   run %4.0f MB %5.1f s" % (
            round_, section[:18], call.replace("@LIA.", "")[:28],
            entry["compile_mb"], entry["compile_s"], entry["exec_mb"], entry["exec_s"]), file=sys.stderr, flush=True)

# --- the table --------------------------------------------------------------------------------
table, lightest = {}, {}
for entry in results.values():
    for command, megabytes in ((entry["compile"], entry["compile_mb"]), (entry["exec"], entry["exec_mb"])):
        if command.startswith("none"):
            continue
        for name in programs(command):
            table[name] = max(table.get(name, 0.0), megabytes)
            lightest[name] = min(lightest.get(name, megabytes), megabytes)

native = table.pop("./", 0.0)


def weight(megabytes: float) -> int:
    return max(4, math.ceil(megabytes * 1.25 / 4) * 4)


def limit(name, default):
    '''A limit of the container (cgroup v2), or the default without one.'''
    try:
        value = open("/sys/fs/cgroup/" + name).read().split()
        return default if value[0] == "max" else int(value[0]) / (int(value[1]) if len(value) > 1 else 1)
    except (OSError, ValueError):
        return default


print("# measured on %s, %d MB of memory, %d CPUs" % (
    next(line.split("=")[1].strip().strip('"') for line in open("/etc/os-release") if line.startswith("PRETTY_NAME")),
    limit("memory.max", os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")) // 2**20,
    limit("cpu.max", os.cpu_count())))
print("NATIVE = %d" % weight(native))
print("WEIGHTS = {")
for name in sorted(table, key=str.lower):
    print("    %s: %d,%s" % (json.dumps(name), weight(table[name]),
                             "  # lightest example: %d" % weight(lightest[name]) if table[name] > 3 * lightest[name] else ""))
print("}")
json.dump({"%s | %s" % key: value for key, value in results.items()}, open("/tmp/measurements.json", "w"), indent=1)
