"""Exercise real child writes and pause a contender before its first lock."""

import fcntl
import multiprocessing
import os
import shutil
import signal
import sys
import tempfile
from pathlib import Path

from scitex_agentic_journal._records import RecordError, write_text_atomic


def interrupt(save, target, stage):
    def observe(frame, event, arg):
        if target == "copy":
            if event == "call" and frame.f_code == shutil.copyfile.__code__:
                point = "created"
            elif event == "return" and frame.f_code == shutil.copyfile.__code__:
                point = "written"
            elif event in ("c_call", "c_return") and arg is os.rename:
                point = "before" if event == "c_call" else "after"
            else:
                return
        else:
            if event == "return" and frame.f_code == tempfile.mkstemp.__code__:
                frame = frame.f_back
                point = "created"
            elif event == "c_call" and arg is os.fsync:
                point = "written"
            elif event in ("c_call", "c_return") and arg in (os.replace, os.link):
                point = "before" if event == "c_call" else "after"
            else:
                return
            if frame.f_code != write_text_atomic.__code__:
                return
            if not Path(frame.f_locals["path"]).match(target):
                return
        if point == stage:
            os.kill(os.getpid(), signal.SIGKILL)

    def child():
        sys.setprofile(observe)
        save()

    proc = multiprocessing.get_context("fork").Process(target=child)
    proc.start()
    finish(proc, -signal.SIGKILL)


def finish(proc, expected):
    proc.join(10)
    if proc.is_alive():
        proc.kill()
        proc.join()
        raise AssertionError("writer blocked")
    if proc.exitcode != expected:
        raise AssertionError(f"writer exit {proc.exitcode}, expected {expected}")


def overtake(older, newer, snapshot, refused=(RecordError,)):
    """The first process has prepared its inputs but has not acquired the lock."""
    ctx = multiprocessing.get_context("fork")
    parent, worker = ctx.Pipe()

    def observe(frame, event, arg):
        if event == "c_call" and arg is fcntl.flock:
            sys.setprofile(None)
            worker.send(True)
            worker.recv()

    def child():
        sys.setprofile(observe)
        try:
            older()
        except refused:
            pass
        finally:
            sys.setprofile(None)

    proc = ctx.Process(target=child)
    proc.start()
    try:
        if not parent.poll(5) or not parent.recv():
            raise AssertionError("writer never reached its lock")
        newer()
        expected = snapshot()
    finally:
        parent.send(True)
        finish(proc, 0)
    return expected
