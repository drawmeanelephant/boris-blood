/* Standalone rehearsal diagnostic; never qualification evidence. */
#ifdef __APPLE__
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/event.h>
#include <sys/resource.h>
#include <sys/types.h>
#include <sys/utsname.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

extern char **environ;
static double now(void) {
  struct timespec t;
  if (clock_gettime(CLOCK_MONOTONIC, &t))
    return -1;
  return t.tv_sec + t.tv_nsec / 1e9;
}
static void js(const char *s) {
  putchar('"');
  for (; *s; s++) {
    unsigned char c = (unsigned char)*s;
    if (c == '"' || c == '\\') {
      putchar('\\');
      putchar(c);
    } else if (c < 32 || c >= 127)
      printf("\\u%04x", c);
    else
      putchar(c);
  }
  putchar('"');
}

int main(int argc, char **argv) {
  pid_t pid = -1;
  int kq = -1, status = 0, spawned = 0, reaped = 0, result = 1, exit_seen = 0;
  int cleanup_attempted = 0, group_kill_errno = -1;
  unsigned int flags = 0;
  double start = -1, resumed = -1, ended = -1, cleanup_started = -1,
         cleanup_ended = -1;
  struct rusage usage = {0};
  const char *reason = "setup error", *stage = "argument validation";
  struct utsname os = {0};
  if (argc < 5 || strcmp(argv[3], "--")) {
    fprintf(stderr,
            "usage: %s TIMEOUT_SECONDS DELAY_MS -- ABSOLUTE_BINARY [ARGS...]\n",
            argv[0]);
    return 2;
  }
  char *end;
  long timeout = strtol(argv[1], &end, 10);
  if (*end || timeout < 1 || timeout > 120)
    return 2;
  long delay = strtol(argv[2], &end, 10);
  if (*end || delay < 0 || delay > 1000 || argv[4][0] != '/')
    return 2;
  stage = "uname";
  if (uname(&os))
    goto done;
  stage = "spawn setup";
  posix_spawnattr_t attr;
  posix_spawn_file_actions_t actions;
  if (posix_spawnattr_init(&attr))
    goto done;
  if (posix_spawn_file_actions_init(&actions)) {
    posix_spawnattr_destroy(&attr);
    goto done;
  }
  int error = posix_spawnattr_setflags(&attr, POSIX_SPAWN_START_SUSPENDED |
                                                  POSIX_SPAWN_SETPGROUP);
  if (!error)
    error = posix_spawnattr_setpgroup(&attr, 0);
  if (!error)
    error = posix_spawn_file_actions_addopen(&actions, STDIN_FILENO,
                                             "/dev/null", O_RDONLY, 0);
  if (!error)
    error = posix_spawn_file_actions_addopen(&actions, STDOUT_FILENO,
                                             "/dev/null", O_WRONLY, 0);
  if (!error)
    error = posix_spawn_file_actions_addopen(&actions, STDERR_FILENO,
                                             "/dev/null", O_WRONLY, 0);
  stage = "spawn";
  start = now();
  if (!error && start >= 0)
    error = posix_spawn(&pid, argv[4], &actions, &attr, &argv[4], environ);
  else if (!error)
    error = EINVAL;
  posix_spawn_file_actions_destroy(&actions);
  posix_spawnattr_destroy(&attr);
  if (error)
    goto done;
  spawned = 1;
  stage = "kqueue setup";
  kq = kqueue();
  if (kq < 0)
    goto cleanup;
  struct kevent change;
  EV_SET(&change, pid, EVFILT_PROC, EV_ADD | EV_ENABLE | EV_CLEAR,
         NOTE_FORK | NOTE_EXEC | NOTE_EXIT, 0, NULL);
  stage = "event registration";
  if (kevent(kq, &change, 1, NULL, 0, NULL) < 0)
    goto cleanup;
  stage = "resume child";
  resumed = now();
  if (resumed < 0 || kill(pid, SIGCONT))
    goto cleanup;
  if (delay) {
    struct timespec pause = {delay / 1000, (delay % 1000) * 1000000};
    while (nanosleep(&pause, &pause) < 0 && errno == EINTR) {
    }
  }
  double deadline = resumed + timeout;
  while (!exit_seen) {
    stage = "event wait";
    double remaining = deadline - now();
    if (remaining <= 0) {
      reason = "timeout";
      goto cleanup;
    }
    struct timespec wait = {(time_t)remaining,
                            (long)((remaining - (time_t)remaining) * 1e9)};
    struct kevent event;
    int count = kevent(kq, NULL, 0, &event, 1, &wait);
    if (count < 0 && errno == EINTR)
      continue;
    if (count == 0) {
      reason = "timeout";
      goto cleanup;
    }
    if (count != 1 || event.ident != (uintptr_t)pid ||
        event.filter != EVFILT_PROC || (event.flags & EV_ERROR)) {
      reason = "event error";
      goto cleanup;
    }
    flags |= event.fflags;
    if (event.fflags & NOTE_EXIT)
      exit_seen = 1;
    if (flags & (NOTE_FORK | NOTE_EXEC)) {
      reason = "fork or exec observed";
      goto cleanup;
    }
    if (!exit_seen) {
      reason = "unexpected event";
      goto cleanup;
    }
  }
  stage = "wait4";
  ended = now();
  if (ended < 0 || wait4(pid, &status, WNOHANG, &usage) != pid) {
    reason = "missing exit or wait4 error";
    goto cleanup;
  }
  reaped = 1;
  if (!WIFEXITED(status) || WEXITSTATUS(status) != 0 || usage.ru_maxrss <= 0) {
    reason = "abnormal exit or missing RSS";
    goto cleanup;
  }
  reason = "no fork or exec observed; notification losslessness unverified";
  result = 0;
cleanup:
  if (result && spawned && (!reaped || (flags & (NOTE_FORK | NOTE_EXEC)))) {
    cleanup_attempted = 1;
    cleanup_started = now();
    if (kill(-pid, SIGKILL) < 0)
      group_kill_errno = errno;
    else
      group_kill_errno = 0;
    kill(pid, SIGKILL);
    if (!reaped && exit_seen && wait4(pid, &status, WNOHANG, &usage) == pid)
      reaped = 1;
    if (kq >= 0 && !reaped) {
      double until = now() + 2.0;
      while (now() < until && !reaped) {
        struct timespec wait = {0, 200000000};
        struct kevent event;
        int count = kevent(kq, NULL, 0, &event, 1, &wait);
        if (count == 1 && event.ident == (uintptr_t)pid &&
            (event.fflags & NOTE_EXIT)) {
          flags |= event.fflags;
          exit_seen = 1;
          if (wait4(pid, &status, WNOHANG, &usage) == pid)
            reaped = 1;
        } else if (count < 0 && errno != EINTR)
          break;
      }
    }
    double until = now() + 2.0;
    while (!reaped && now() < until) {
      pid_t waited = wait4(pid, &status, WNOHANG, &usage);
      if (waited == pid) {
        reaped = 1;
        break;
      }
      if (waited < 0 && errno != EINTR)
        break;
      struct timespec pause = {0, 10000000};
      nanosleep(&pause, NULL);
    }
    cleanup_ended = now();
  }
  if (kq >= 0)
    close(kq);
done:
  printf("{\"qualification\":\"pending\",\"diagnostic\":");
  js(result ? "rejected" : "observed-no-child");
  printf(",\"reason\":");
  js(reason);
  printf(",\"system\":");
  js(os.sysname);
  printf(",\"kernel\":");
  js(os.release);
  printf(",\"kernel_version\":");
  js(os.version);
  printf(",\"failure_stage\":");
  js(result ? stage : "complete");
  printf(",\"command\":[");
  for (int i = 4; i < argc; i++) {
    if (i > 4)
      putchar(',');
    js(argv[i]);
  }
  putchar(']');
  printf(
      ",\"timeout_seconds\":%ld,\"flags\":%u,\"exit_observed\":%s,\"reaped\":%"
      "s,\"cleanup_attempted\":%s,\"group_kill_errno\":%d,\"cleanup_seconds\":%"
      ".9f,\"wait_status\":%d,\"maxrss_bytes\":%ld,\"spawn_begin_to_exit_event_"
      "seconds\":%.9f,\"suspended_setup_seconds\":%.9f,\"delay_ms\":%ld}\n",
      timeout, flags, exit_seen ? "true" : "false", reaped ? "true" : "false",
      cleanup_attempted ? "true" : "false", group_kill_errno,
      cleanup_ended >= 0 && cleanup_started >= 0
          ? cleanup_ended - cleanup_started
          : -1.0,
      status, (long)usage.ru_maxrss,
      ended >= 0 && start >= 0 ? ended - start : -1.0,
      resumed >= 0 && start >= 0 ? resumed - start : -1.0, delay);
  return result;
}
#else
#include <stdio.h>
int main(void) {
  fputs("{\"qualification\":\"pending\",\"diagnostic\":\"unsupported\"}\n",
        stdout);
  return 1;
}
#endif
