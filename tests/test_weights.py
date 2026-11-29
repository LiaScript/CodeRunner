'''
Unit tests of the weights and of the two copies of the template in README.md, without a server:

    python3 -m unittest tests.test_weights
'''

import difflib
import os
import re
import unittest

from weights import DEFAULT, LIGHT, NATIVE, WEIGHTS, estimate, programs

import weights

README = os.path.join(os.path.dirname(os.path.abspath(weights.__file__)), "README.md")


class WeightsTest(unittest.TestCase):
    def test_programs_of_a_command(self):
        for command, expected in (
                ("gcc -Wall main.c -o a.out", ["gcc"]),
                ("./a.out", ["./"]),
                ("nasm -felf64 main.asm && ld main.o", ["nasm", "ld"]),
                ('sh -c "cat main.R - | R --interactive"', ["R"]),
                ('inform -o main.inf > compile.log && [ -f "main.z5" ] || { cat compile.log >&2; exit 1; }', ["inform"]),
                ("/usr/games/dfrotz main.z5", ["dfrotz"]),
                ("env A=1 B=2 dotnet build -nologo", ["dotnet"]),
                ("timeout -k 5 300 python3 main.py", ["python3"]),
                ("python3 main.py 2>&1 | head -3", ["python3"]),
                ("dotnet bin/Debug/net10.0/project.dll", ["dotnet *.dll"]),
                ("dotnet build -nologo", ["dotnet"])):
            self.assertEqual(programs(command), expected, command)

    def test_estimate(self):
        self.assertEqual(estimate("./main"), NATIVE)
        self.assertEqual(estimate("some-unknown-tool --flag"), DEFAULT)
        self.assertEqual(estimate("true && javac Main.java || ./fallback"), WEIGHTS["javac"])
        self.assertLess(estimate("nasm -felf64 main.asm && ld main.o"), estimate("g++ main.cpp"))
        self.assertLess(estimate("g++ main.cpp"), estimate("kotlinc main.kt"))

    def test_weight_by_the_files_of_the_run(self):
        self.assertEqual(estimate("python3 main.py", "main.py\nprint(1)"), LIGHT["python3"])
        self.assertEqual(estimate("python3 main.py", "main.py\nimport os\nimport numpy as np"), WEIGHTS["python3"])
        self.assertEqual(estimate("python3 main.py", "main.py\n    from matplotlib import pyplot"), WEIGHTS["python3"])
        self.assertEqual(estimate("dotnet build", "Program.cs\nConsole.WriteLine(1);"), LIGHT["dotnet"])
        self.assertEqual(estimate("dotnet build", "Program.fs\nprintfn \"x\""), WEIGHTS["dotnet"])

    def test_every_language_of_the_readme_has_a_weight(self):
        # a new language needs its weight: run tools/measure_weights.py
        header = open(README, encoding="utf8").read().split("-->", 1)[0]
        missing = set()

        for line in re.findall(r"^@LIA\.eval\(.*$|^@LIA\.\w+:\s+@LIA\.eval\(.*$", header, re.M):
            for command in re.findall(r"`([^`]*)`", line)[1:3]:
                if not command.startswith("none"):
                    missing |= {name for name in programs(re.sub(r"@\d", "x", command)) if name != "./" and name not in WEIGHTS}

        self.assertEqual(missing, set())


class ReadmeTest(unittest.TestCase):
    def test_the_implementation_section_repeats_the_header(self):
        # courses copy the code from that section, so it has to be the code that runs
        header, body = open(README, encoding="utf8").read().split("-->", 1)
        copy = re.search(r"^## Implementation\n.*?^(`{3,})[^\n]*\n(.*?)^\1$", body, re.M | re.S).group(2)
        diff = list(difflib.unified_diff(header[header.index("@onload"):].strip().split("\n"),
                                         copy.strip().split("\n"), "header", "Implementation", lineterm="", n=1))
        if diff:
            self.fail("\n" + "\n".join(diff))


if __name__ == "__main__":
    unittest.main()
