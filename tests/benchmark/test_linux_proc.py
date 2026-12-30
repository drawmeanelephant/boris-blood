"""Regression checks for the standalone Linux process-event diagnostic."""
import json
import os
import pathlib
import platform
import subprocess
import tempfile
import time
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[2]
CHILD_SOURCE = r'''#include <sys/ptrace.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <spawn.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
extern char **environ;
static void *thread_main(void *arg) { (void)arg; return NULL; }
int main(int argc, char **argv) {
    if (argc < 2) return 2;
    if (!strcmp(argv[1], "constants")) {
        printf("%u %u %u %u %u\n",
               1u << PTRACE_EVENT_FORK,
               1u << PTRACE_EVENT_VFORK,
               1u << PTRACE_EVENT_CLONE,
               1u << PTRACE_EVENT_EXEC,
               1u << PTRACE_EVENT_EXIT);
        return 0;
    }
    if (!strcmp(argv[1], "thread")) {
        pthread_t thread; if (pthread_create(&thread, NULL, thread_main, NULL)) return 3;
        return pthread_join(thread, NULL) != 0;
    }
    if (!strcmp(argv[1], "fork")) {
        pid_t child=fork(); if (child<0) return 4;
        if (child==0) _exit(0);
        return waitpid(child, NULL, 0)<0;
    }
    if (!strcmp(argv[1], "spawn")) {
        pid_t child; char *args[]={"true",NULL};
        if (posix_spawn(&child, "/usr/bin/true", NULL, NULL, args, environ)) return 5;
        return waitpid(child, NULL, 0)<0;
    }
    if (!strcmp(argv[1], "exec")) { execl("/usr/bin/true", "true", (char *)NULL); return 6; }
    if (!strcmp(argv[1], "fail")) return 17;
    if (!strcmp(argv[1], "sleep")) { sleep(15); return 0; }
    if (!strcmp(argv[1], "tree") && argc==3) {
        pid_t child=fork(); if (child<0) return 7;
        if (child==0) { FILE *f=fopen(argv[2], "w"); if (f) { fprintf(f, "%d\n", getpid()); fclose(f); } for (;;) pause(); }
        for (;;) pause();
    }
    return 8;
}
'''


@unittest.skipUnless(platform.system() == "Linux", "Linux ptrace diagnostic")
class LinuxProcDiagnostic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="boris-linux-proc-test-")
        cls.tmp = pathlib.Path(cls.temp.name)
        cls.diagnostic = cls.tmp / "benchmark-linux-proc"
        cls.child = cls.tmp / "child"
        subprocess.run(
            [
                "cc",
                "-Wall",
                "-Wextra",
                "-Werror",
                str(ROOT / "scripts/benchmark_linux_proc.c"),
                "-o",
                str(cls.diagnostic),
            ],
            check=True,
        )
        child_source = cls.tmp / "child.c"
        child_source.write_text(CHILD_SOURCE)
        subprocess.run(
            [
                "cc",
                "-Wall",
                "-Wextra",
                "-Werror",
                str(child_source),
                "-o",
                str(cls.child),
                "-pthread",
            ],
            check=True,
        )
        values = subprocess.check_output([str(cls.child), "constants"], text=True).split()
        (
            cls.flag_fork,
            cls.flag_vfork,
            cls.flag_clone,
            cls.flag_exec,
            cls.flag_exit,
        ) = map(int, values)
        cls.flag_child_creation = cls.flag_fork | cls.flag_vfork | cls.flag_clone

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def run_diag(self, mode, timeout="3", delay="0", *args):
        output = subprocess.run(
            [
                str(self.diagnostic),
                timeout,
                delay,
                "--",
                str(self.child),
                mode,
                *map(str, args),
            ],
            capture_output=True,
            text=True,
            timeout=8,
        )
        return output.returncode, json.loads(output.stdout)

    def test_thread_only_is_inconclusive(self):
        code, data = self.run_diag("thread")
        self.assertEqual(code, 0, data)
        self.assertEqual(data["diagnostic"], "observed-no-child")
        self.assertEqual(data["qualification"], "pending")
        self.assertTrue(data["flags"] & self.flag_exit)
        self.assertFalse(data["flags"] & (self.flag_child_creation | self.flag_exec))
        self.assertTrue(data["reaped"])
        self.assertGreater(data["maxrss_bytes"], 0)
        self.assertEqual(data["maxrss_bytes"] % 1024, 0)
        self.assertGreaterEqual(data["spawn_begin_to_exit_event_seconds"], 0)
        self.assertEqual(data["command"][1:], ["thread"])

    def test_fork_and_spawn_are_rejected_with_delayed_coalescing(self):
        for mode in ("fork", "spawn"):
            with self.subTest(mode=mode):
                code, data = self.run_diag(mode, "3", "250")
                self.assertNotEqual(code, 0)
                self.assertEqual(data["diagnostic"], "rejected")
                self.assertEqual(data["qualification"], "pending")
                self.assertTrue(data["flags"] & self.flag_child_creation)
                self.assertTrue(data["flags"] & self.flag_exit)
                self.assertTrue(data["reaped"])
                self.assertEqual(data["cleanup_attempted"], True)
                self.assertLess(data["cleanup_seconds"], 4)

    def test_exec_is_rejected(self):
        code, data = self.run_diag("exec")
        self.assertNotEqual(code, 0)
        self.assertEqual(data["diagnostic"], "rejected")
        self.assertEqual(data["qualification"], "pending")
        self.assertTrue(data["flags"] & self.flag_exec)
        self.assertTrue(data["flags"] & self.flag_exit)
        self.assertTrue(data["reaped"])

    def test_abnormal_exit_is_rejected(self):
        code, data = self.run_diag("fail")
        self.assertNotEqual(code, 0)
        self.assertEqual(data["reason"], "abnormal exit or missing RSS")
        self.assertTrue(data["reaped"])

    def test_non_utf8_command_byte_still_emits_valid_json(self):
        output = subprocess.run(
            [
                os.fsencode(self.diagnostic),
                b"3",
                b"0",
                b"--",
                os.fsencode(self.child),
                b"\xff",
            ],
            capture_output=True,
            timeout=8,
        )
        data = json.loads(output.stdout)
        self.assertEqual(data["command"][-1], "\u00ff")

    def test_fork_kills_and_reaps_process_group(self):
        pid_path = self.tmp / "descendant.pid"
        code, data = self.run_diag("tree", "1", "100", pid_path)
        self.assertNotEqual(code, 0)
        self.assertEqual(data["reason"], "fork or exec observed")
        self.assertTrue(data["cleanup_attempted"])
        self.assertEqual(data["group_kill_errno"], 0)
        self.assertTrue(data["reaped"])
        self.assertLess(data["cleanup_seconds"], 4)
        deadline = time.monotonic() + 2
        if pid_path.exists():
            child_pid = int(pid_path.read_text())
            while time.monotonic() < deadline:
                try:
                    os.kill(child_pid, 0)
                except ProcessLookupError:
                    break
                time.sleep(0.025)
            else:
                self.fail(f"process-group descendant {child_pid} survived cleanup")

    def test_timeout_is_bounded(self):
        started = time.monotonic()
        code, data = self.run_diag("sleep", "1")
        self.assertNotEqual(code, 0)
        self.assertEqual(data["reason"], "timeout")
        self.assertTrue(data["cleanup_attempted"])
        self.assertEqual(data["group_kill_errno"], 0)
        self.assertTrue(data["reaped"])
        self.assertLess(time.monotonic() - started, 5)


if __name__ == "__main__":
    unittest.main()
