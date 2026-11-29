'''
Unit tests of the lock of a run (jail.py), without a server:

    python3 -m unittest tests.test_jail

They need Landlock (Linux 5.13). Every version the kernel offers is tried: an older one
has fewer rights to give up, and signals are limited from version 6 on.
'''

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import jail

REPO = os.path.dirname(os.path.abspath(jail.__file__))

# what a run can do: in its own folder, with the folder of another run, with a process outside
PROBE = '''
import os, sys

def tried(action):
    try:
        action()
        return "yes"
    except OSError:
        return "no"

other, outside = sys.argv[1], int(sys.argv[2])
print("own:" + tried(lambda: open("own.txt", "w").close()),
      "list:" + tried(lambda: os.listdir("..")),
      "read:" + tried(lambda: open(other + "/secret.txt").close()),
      "write:" + tried(lambda: open(other + "/new.txt", "w").close()),
      "signal:" + tried(lambda: os.kill(outside, 0)))
'''


@unittest.skipUnless(jail.version(), "no Landlock on this system")
class JailTest(unittest.TestCase):
    def setUp(self):
        self.runs = tempfile.mkdtemp()
        self.own, self.other = os.path.join(self.runs, "own"), os.path.join(self.runs, "other")
        os.mkdir(self.own)
        os.mkdir(self.other)
        open(os.path.join(self.other, "secret.txt"), "w").close()

    def tearDown(self):
        shutil.rmtree(self.runs)

    def run_in(self, command):
        return subprocess.run(command + [self.other, str(os.getpid())], cwd=self.own, capture_output=True, text=True,
                              env=dict(os.environ, PYTHONPATH=REPO))

    def test_without_the_lock_everything_is_open(self):
        self.assertEqual(self.run_in([sys.executable, "-c", PROBE]).stdout.split(),
                         ["own:yes", "list:yes", "read:yes", "write:yes", "signal:yes"])

    def test_every_version_of_landlock(self):
        for abi in range(1, jail.version() + 1):
            out = self.run_in([sys.executable, "-c", "import jail, os\njail.lock(os.getcwd(), %d)\n%s" % (abi, PROBE)])
            self.assertEqual(out.stdout.split(), ["own:yes", "list:no", "read:no", "write:no",
                                                  "signal:" + ("no" if abi >= 6 else "yes")], [abi, out.stderr])

    def test_the_command(self):
        # as helper.py starts it: temporary files go to the folder of the run
        out = self.run_in([sys.executable, "-I", "-S", os.path.join(REPO, "jail.py"), "sh", "-c", 'echo "$TMPDIR"; cat "$0/secret.txt"'])
        self.assertEqual(out.stdout.strip(), os.path.join(os.path.realpath(self.own), ".tmp"))
        self.assertIn("Permission denied", out.stderr)
        self.assertTrue(os.path.isdir(os.path.join(self.own, ".tmp")))

        out = self.run_in([sys.executable, "-I", "-S", os.path.join(REPO, "jail.py"), "no-such-program"])
        self.assertIn("no-such-program: No such file or directory", out.stderr)
        self.assertNotEqual(out.returncode, 0)

    def test_a_folder_above_the_run_is_never_writable(self):
        # HOME=/ or HOME above the folder must not open the other runs again
        for home in ("/", self.runs, os.path.dirname(self.runs)):
            out = subprocess.run([sys.executable, "-I", "-S", os.path.join(REPO, "jail.py"), "cat", self.other + "/secret.txt"],
                                 cwd=self.own, capture_output=True, text=True, env=dict(os.environ, HOME=home))
            self.assertIn("Permission denied", out.stderr, home)


if __name__ == "__main__":
    unittest.main()
