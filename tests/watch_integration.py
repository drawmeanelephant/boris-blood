#!/usr/bin/env python3
"""Run the same authoring session against a Blood binary or the pinned Zig export."""

import http.client
import json
import select
import signal
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path


def edit(file, text):
    temp = file.with_suffix(".tmp")
    temp.write_text(text, encoding="utf-8")
    temp.replace(file)


def event(proc, name, **fields):
    assert select.select([proc.stderr], [], [], 15)[0], f"timeout waiting for {name}"
    line = proc.stderr.readline()
    assert line.endswith(b"\n"), (proc.poll(), name, line)
    row = json.loads(line)
    expected = dict(event=name, **fields)
    if name in ("build-succeeded", "build-failed"):
        duration = row["duration_ms"]
        assert type(duration) is int and duration >= 0, row
        expected["duration_ms"] = duration
    assert row == expected and list(row) == list(expected), (row, expected)
    assert line == (json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode(), line
    return row


@contextmanager
def watcher(binary, site, *args):
    theme = [] if "--profile" in args else ["--theme", "theme"]
    with subprocess.Popen([binary, *args, "--watch-json", *theme],
                          cwd=site, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0) as proc:
        try:
            event(proc, "hello", watch_events_schema=1, compiler="boris/2026.12.3")
            yield proc
        finally:
            if proc.poll() is None:
                proc.kill()


def stop(proc, sig):
    proc.send_signal(sig)
    event(proc, "watch-stopped", reason="signal")
    assert proc.wait(timeout=5) == 0
    assert proc.communicate() == (b"", b"")


def cycle(proc, mode, pages, changed=None, error=None):
    fields = dict(phase="initial" if changed is None else "rebuild", mode=mode, targets=["default"])
    if changed is not None:
        fields["changed"] = changed
    event(proc, "build-started", **fields)
    if error:
        event(proc, "build-failed", **fields, errors=1, diagnostics=[error], recoverable=True)
    else:
        event(proc, "build-succeeded", **fields, pages_written=pages)
    if changed is None:
        event(proc, "watcher-started", mode=mode, targets=["default"])


def fetch(port, path, status=200, **headers):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.request("GET", path, headers=headers)
        response = conn.getresponse()
        assert response.status == status, (path, response.status)
        return response.read()
    finally:
        conn.close()


def sse(response, name, generation):
    assert response.readline() == f"event: {name}\n".encode()
    assert response.readline() == f"data: {generation}\n".encode()
    assert response.readline() == b"\n"


def tree(root):
    return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}


INVALID = "---\ntitle: Home\nparent: gone\n---\n# Broken\n"
ERROR = dict(severity="error", code="EPARENTMISSING", message='parent "gone" does not exist',
             remediation="Create the parent document or fix the parent id", sourcePath="index.md",
             line=3, column=1, id="index")


def publish(binary, site):
    src = site / "content/index.md"
    dist = site / "dist"
    edit(src, "# Home\n\nVersion one.\n")
    edit(site / "content/child.md", "# Child\n")
    with watcher(binary, site, "watch", "--serve", "--port", "0", "--quiet") as proc:
        cycle(proc, "html", 2)
        assert select.select([proc.stderr], [], [], 10)[0]
        started = json.loads(proc.stderr.readline())
        port = started["port"]
        url = f"http://127.0.0.1:{port}/"
        assert started == dict(event="serve-started", url=url, helper=url+"__boris/", port=port)
        assert b"Version one" in fetch(port, "/")
        assert b"EventSource" in fetch(port, "/__boris/")
        fetch(port, "/", 403, Host="untrusted.example")
        fetch(port, "/../content/index.md", 404)
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        conn.request("GET", "/__boris/events")
        with conn.getresponse() as stream:
            sse(stream, "reload", 1)
            child = dist / "child.html"
            original = child.stat()
            edit(src, "# Home\n\nVersion two.\n")
            cycle(proc, "html", 1, ["index.md"])
            sse(stream, "reload", 2)
            assert original.st_ino == child.stat().st_ino
            assert b"Version two" in fetch(port, "/")
            good = tree(dist)
            edit(src, INVALID)
            cycle(proc, "html", None, ["index.md"], ERROR)
            sse(stream, "stale", 3)
            assert tree(dist) == good
            page = fetch(port, "/")
            assert b"Version two" in page and b"__boris-stale" in page
            status = json.loads(fetch(port, "/__boris/status"))
            assert status["state"] == "failed" and status["stale_reason"] == "failed_rebuild"
            assert "EPARENTMISSING" in status["last_error"]
            edit(src, "# Home\n\nRecovered.\n")
            cycle(proc, "html", 1, ["index.md"])
            sse(stream, "reload", 4)
            page = fetch(port, "/")
            assert b"Recovered" in page and b"__boris-stale" not in page
            assert json.loads(fetch(port, "/__boris/status"))["state"] == "ok"
            assert b"Recovered" in (dist / "index.html").read_bytes()
            layout = site / "theme/layouts/main.html"
            edit(layout, "<html>missing marker</html>")
            cycle(proc, "html", None, ["theme/layouts/main.html"], dict(
                severity="error", code="ELAYOUTMISSINGMARKER",
                message="failed to load layout theme/layouts/main.html: LayoutMissingMarker",
                remediation="Add the required {{content}} (and any other referenced slot) marker to the layout template",
                sourcePath="theme/layouts/main.html", line=None, column=None, id=None))
            sse(stream, "stale", 5)
            assert b"Recovered" in (dist / "index.html").read_bytes()
            edit(layout, "<html><body>New layout {{content}}</body></html>")
            cycle(proc, "html", 2, ["theme/layouts/main.html"])
            sse(stream, "reload", 6)
            assert b"New layout" in fetch(port, "/")
            stop(proc, signal.SIGTERM)
        conn.close()


def await_report(path, ok):
    # Zig emits the event before replacing the report.
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if path.exists():
            report = json.loads(path.read_bytes())
            if report["ok"] is ok:
                return report
        time.sleep(0.02)
    raise AssertionError(f"missing validation report for ok={ok}")


def validate(binary, site):
    src = site / "content/index.md"
    edit(src, INVALID)
    before = tree(site / "dist")
    report = site / "report.json"
    with watcher(binary, site, "validate", "--watch", "--report", "report.json") as proc:
        cycle(proc, "validate", None, error=ERROR)
        assert await_report(report, False)["diagnostics"] == [ERROR]
        edit(src, "# Valid again\n")
        cycle(proc, "validate", None, ["index.md"])
        assert await_report(report, True)["diagnostics"] == []
        assert tree(site / "dist") == before
        stop(proc, signal.SIGINT)


def multi_target_diagnostics(binary):
    with tempfile.TemporaryDirectory(prefix="boris-watch-multi-") as root:
        site = Path(root)
        (site / "content").mkdir()
        (site / "theme/layouts").mkdir(parents=True)
        edit(site / "theme/layouts/main.html", "{{content}}\n")
        edit(site / "content/index.md", INVALID)
        with watcher(binary, site, "watch", "--target", "a=one", "--target", "b=two") as proc:
            fields = dict(phase="initial", mode="html", targets=["a", "b"])
            event(proc, "build-started", **fields)
            event(proc, "build-failed", **fields, errors=1, diagnostics=[ERROR], recoverable=True)
            event(proc, "watcher-started", mode="html", targets=["a", "b"])
            stop(proc, signal.SIGTERM)


def exact_layout_rebuild(binary):
    with tempfile.TemporaryDirectory(prefix="boris-watch-rule-") as root:
        site = Path(root)
        (site / "content").mkdir()
        (site / "theme/layouts").mkdir(parents=True)
        edit(site / "theme/layouts/main.html", "Fallback {{content}}")
        alt = "theme/layouts/alt.html"
        edit(site / alt, "Selected {{content}}")
        edit(site / "content/index.md", "# Home")
        edit(site / "content/other.md", "# Other")
        with watcher(binary, site, "watch", "--layout-rule", "default", "id:index", alt) as proc:
            cycle(proc, "html", 2)
            assert "Selected" in (site / "dist/index.html").read_text()
            assert "Fallback" in (site / "dist/other.html").read_text()
            edit(site / alt, "Changed {{content}}")
            cycle(proc, "html", 1, [alt])
            assert "Changed" in (site / "dist/index.html").read_text()
            stop(proc, signal.SIGTERM)


def secondary_output_events(binary):
    with tempfile.TemporaryDirectory(prefix="boris-watch-secondary-") as root:
        site = Path(root)
        (site / "content").mkdir()
        (site / "theme/layouts").mkdir(parents=True)
        edit(site / "theme/layouts/main.html", "{{content}}")
        edit(site / "content/index.md", "# Home")
        with watcher(binary, site, "watch", "--target", "b=theme/two", "--target", "a=one") as proc:
            fields = dict(phase="initial", mode="html", targets=["a", "b"])
            event(proc, "build-started", **fields)
            event(proc, "build-succeeded", **fields, pages_written=2)
            event(proc, "watcher-started", mode="html", targets=["a", "b"])
            edit(site / "content/index.md", "# Updated")
            fields.update(phase="rebuild", changed=["index.md"])
            event(proc, "build-started", **fields)
            event(proc, "build-succeeded", **fields, pages_written=2)
            for out in ("one", "theme/two"):
                assert b"Updated" in (site / out / "index.html").read_bytes()
            assert not select.select([proc.stderr], [], [], 1)[0], "output triggered a rebuild"
            stop(proc, signal.SIGTERM)


def watch_restart(binary):
    with tempfile.TemporaryDirectory(prefix="boris-watch-restart-") as root:
        site = Path(root)
        (site / "content").mkdir()
        (site / "theme/layouts").mkdir(parents=True)
        (site / "static").mkdir()
        edit(site / "theme/layouts/main.html", "{{content}}")
        src = site / "content/index.md"
        edit(src, "# New")
        edit(site / "content/child.md", "# Child")
        edit(site / "static/robots.txt", "owned")
        dist = site / "dist"
        args = ("watch", "--static-dir", "static")
        with watcher(binary, site, *args) as proc:
            cycle(proc, "html", 2)
            stop(proc, signal.SIGTERM)
        edit(dist / "deployment.txt", "unmanaged")
        good = tree(dist)
        child = (dist / "child.html").stat()
        (site / "static/robots.txt").unlink()
        edit(src, INVALID)
        with watcher(binary, site, *args) as proc:
            cycle(proc, "html", None, error=ERROR)
            stop(proc, signal.SIGTERM)
        assert tree(dist) == good
        edit(src, "# New\n")
        with watcher(binary, site, *args) as proc:
            cycle(proc, "html", 1)
            stop(proc, signal.SIGTERM)
        assert (dist / "child.html").stat().st_ino == child.st_ino
        assert (dist / "deployment.txt").read_text() == "unmanaged"
        assert not (dist / "robots.txt").exists()
        assert b"robots.txt" not in (dist / "_boris/proof/artifacts.json").read_bytes()
        with watcher(binary, site, *args) as proc:
            cycle(proc, "html", 0)
            stop(proc, signal.SIGTERM)


def static_rebuild(binary):
    with tempfile.TemporaryDirectory(prefix="boris-watch-static-") as root:
        site = Path(root)
        (site / "content").mkdir()
        (site / "theme/layouts").mkdir(parents=True)
        (site / "static").mkdir()
        edit(site / "theme/layouts/main.html", "{{content}}")
        src = site / "content/index.md"
        edit(src, "# New")
        edit(site / "static/robots.txt", "keep")
        dist = site / "dist"
        with watcher(binary, site, "watch", "--static-dir", "static") as proc:
            cycle(proc, "html", 1)
            inventory = dist / "_boris/proof/artifacts.json"
            records = json.loads(inventory.read_bytes())["artifacts"]
            assert [(a["path"], a["producer"]) for a in records if a["kind"] == "static-file"] == [
                ("robots.txt", "static-files")]
            edit(dist / "deploy.txt", "unmanaged")
            page = dist / "index.html"
            original = page.stat()
            edit(src, "# New\n")
            cycle(proc, "html", 1, ["index.md"])
            assert page.stat().st_ino != original.st_ino
            good = tree(dist)
            edit(src, "# New\n\n[bad](gone.md)")
            errors = [dict(severity="error", code="EROUTEMISSING",
                           message="does not resolve to a published output [fix the path, or publish the file it names]",
                           remediation="Fix the path, or publish the file it names",
                           sourcePath="index.html", line=2, column=None, id=None),
                      dict(severity="error", code="ELAYOUT",
                           message="target 'default' compilation failed: LinkAuditFailed",
                           remediation="Fix the layout template and retry the build",
                           sourcePath="theme/layouts/main.html", line=None, column=None, id=None)]
            for changed in ("index.md", "static/robots.txt"):
                if changed.startswith("static/"):
                    (site / changed).unlink()
                fields = dict(phase="rebuild", mode="html", targets=["default"], changed=[changed])
                event(proc, "build-started", **fields)
                event(proc, "build-failed", **fields, errors=2, diagnostics=errors, recoverable=True)
                assert tree(dist) == good
            edit(src, "# New\n")
            cycle(proc, "html", 0, ["index.md"])
            assert not (dist / "robots.txt").exists()
            assert (dist / "deploy.txt").read_text() == "unmanaged"
            assert b"robots.txt" not in inventory.read_bytes()
            stop(proc, signal.SIGTERM)


def target_safety(binary):
    for other, name, path in (("one/sub", "a", "one"), ("one", "a", "one"),
                              ("one.boris-stage/sub", "a", "one"),
                              ("content/out", "b", "content/out"),
                              ("theme/layouts/out", "b", "theme/layouts/out"),
                              ("link", "b", "link"), ("bad", "b", "bad")):
        with tempfile.TemporaryDirectory(prefix="boris-watch-target-") as root:
            site = Path(root)
            (site / "content").mkdir()
            (site / "theme/layouts").mkdir(parents=True)
            (site / "one").mkdir()
            edit(site / "theme/layouts/main.html", "{{content}}")
            edit(site / "content/index.md", "# New\n")
            edit(site / "one/index.html", "previous")
            edit(site / "one/stale.html", "keep")
            (site / "link").symlink_to("one")
            edit(site / "bad", "keep")
            before = tree(site)
            reason = "TargetOutputCollision"
            hint = (f'Move target \'{name}\' output "{path}" so it does not nest with the '
                    'content root, a layout path, or another target output')
            if other == "link":
                reason = "TargetOutputSymlink"
                hint = 'Remove the symlink at "link" or choose a different output directory for target \'b\''
            error = dict(severity="error", code="EUSAGE",
                         message=f"invalid configuration for target '{name}': {reason}",
                         remediation=hint, sourcePath=path, line=None, column=None, id=None)
            if other == "bad":
                error.update(code="ELAYOUT", message="target 'b' compilation failed: NotDir",
                             remediation="Fix the layout template and retry the build",
                             sourcePath="theme/layouts/main.html")
            with watcher(binary, site, "watch", "--target", "a=one", "--target", f"b={other}") as proc:
                fields = dict(phase="initial", mode="html", targets=["a", "b"])
                event(proc, "build-started", **fields)
                event(proc, "build-failed", **fields, errors=1, diagnostics=[error], recoverable=False)
                assert proc.wait(timeout=5) == (3 if other == "bad" else 2)
            if other == "bad":
                assert b"New" in (site / "one/index.html").read_bytes()
                assert (site / "bad").read_text() == "keep"
            else:
                assert tree(site) == before
                assert (site / "link").is_symlink()


def nested_output_symlink(binary):
    with tempfile.TemporaryDirectory(prefix="boris-watch-output-link-") as root:
        site = Path(root)
        (site / "content").mkdir()
        (site / "theme/layouts").mkdir(parents=True)
        (site / "dist").mkdir()
        (site / "victim").mkdir()
        edit(site / "content/index.md", "# Home\n")
        edit(site / "theme/layouts/main.html", "{{content}}\n")
        edit(site / "dist/index.html", "previous")
        edit(site / "victim/keep", "safe")
        (site / "dist/_boris").symlink_to("../victim", target_is_directory=True)
        with watcher(binary, site, "watch") as proc:
            fields = dict(phase="initial", mode="html", targets=["default"])
            event(proc, "build-started", **fields)
            error = dict(severity="error", code="EUSAGE",
                         message="target 'default' compilation failed: TargetOutputSymlink",
                         remediation='Remove the symlink at "dist" or choose a different output directory for target \'default\'',
                         sourcePath="dist", line=None, column=None, id=None)
            event(proc, "build-failed", **fields, errors=1, diagnostics=[error], recoverable=False)
            assert proc.wait(timeout=5) == 2
        assert (site / "dist/_boris").is_symlink()
        assert (site / "dist/index.html").read_text() == "previous"
        assert (site / "victim/keep").read_text() == "safe"


def missing_image_diagnostics(binary):
    with tempfile.TemporaryDirectory(prefix="boris-watch-image-") as root:
        site = Path(root)
        (site / "content").mkdir()
        (site / "theme/layouts").mkdir(parents=True)
        edit(site / "content/index.md", "# Home\n\n![bad](missing.png)\n")
        edit(site / "theme/layouts/main.html", "{{content}}\n")
        errors = [dict(severity="error", code="EASSET",
                       message="content-local image asset not found in page sibling tree: missing.png",
                       remediation="Place the file under the page's sibling <stem>.assets/ directory",
                       sourcePath="index.md", line=3, column=1, id=None),
                  dict(severity="error", code="ELAYOUT",
                       message="target 'default' compilation failed: AssetFailed",
                       remediation="Fix the layout template and retry the build",
                       sourcePath="theme/layouts/main.html", line=None, column=None, id=None)]
        for args, mode in ((["watch"], "html"), (["validate", "--watch"], "validate")):
            with watcher(binary, site, *args) as proc:
                fields = dict(phase="initial", mode=mode, targets=["default"])
                event(proc, "build-started", **fields)
                event(proc, "build-failed", **fields, errors=2, diagnostics=errors, recoverable=True)
                event(proc, "watcher-started", mode=mode, targets=["default"])
                stop(proc, signal.SIGTERM)


def starter_profile(binary):
    with tempfile.TemporaryDirectory(prefix="boris-watch-profile-") as root:
        subprocess.run([binary, "init", "site", "--type", "blog", "--quiet"],
                       cwd=root, check=True, timeout=30)
        site = Path(root) / "site"
        with watcher(binary, site, "watch", "--profile", "boris.json") as proc:
            fields = dict(phase="initial", mode="html", targets=["public"])
            event(proc, "build-started", **fields)
            event(proc, "build-succeeded", **fields, pages_written=7)
            event(proc, "watcher-started", mode="html", targets=["public"])
            dist = site / "dist"
            inventory = json.loads((dist / "_boris/proof/artifacts.json").read_bytes())
            assert inventory["target"] == "public"
            assert (dist / "feed.xml").is_file() and (dist / "sitemap.xml").is_file()
            stop(proc, signal.SIGINT)


def main(binary):
    starter_profile(binary)
    with tempfile.TemporaryDirectory(prefix="boris-watch-") as root:
        site = Path(root)
        (site / "content").mkdir()
        (site / "theme/layouts").mkdir(parents=True)
        edit(site / "theme/layouts/main.html", "<html><body>{{content}}</body></html>\n")
        for args in (["--watch", "--out=ir"], ["watch", "--out", "ir"],
                     ["--watch-json"], ["validate", "--watch", "--html-dir=dist"]):
            result = subprocess.run([binary, *args], cwd=site, capture_output=True, timeout=5)
            assert result.returncode == 2 and not result.stdout
            assert result.stderr == (b"error: conflicting options (try --help)\n"
                                     b"usage: boris <command> [options] (run boris --help for the full option list)\n")
        with watcher(binary, site, "--watch", "--input", "missing") as proc:
            fields = dict(phase="initial", mode="html", targets=["default"])
            event(proc, "build-started", **fields)
            event(proc, "build-failed", **fields, errors=0, diagnostics=[], recoverable=False)
            assert proc.wait(timeout=5) == 3 and proc.communicate() == (b"", b"")
        with socket.socket() as reserved:
            reserved.bind(("127.0.0.1", 0))
            reserved.listen()
            result = subprocess.run([binary, "watch", "--watch-json", "--theme", "theme",
                                     "--port", str(reserved.getsockname()[1])],
                                    cwd=site, capture_output=True, timeout=5)
            assert result.returncode == 3 and not result.stdout and not result.stderr
            assert not (site / "dist").exists()
        publish(binary, site)
        validate(binary, site)
    exact_layout_rebuild(binary)
    secondary_output_events(binary)
    watch_restart(binary)
    static_rebuild(binary)
    target_safety(binary)
    multi_target_diagnostics(binary)
    nested_output_symlink(binary)
    missing_image_diagnostics(binary)
    print("watch integration passed")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
