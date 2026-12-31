"""Shared fixtures for journal tests."""

import multiprocessing
import os
import signal
import sys
import tempfile
from inspect import signature
from pathlib import Path

import pytest
from click.testing import CliRunner


@pytest.fixture
def process():
    """Exercise real directory and environment changes, then restore the caller."""
    working_directory = Path.cwd()
    keys = (
        "HOME", "SCITEX_DIR", "SCITEX_AGENTIC_JOURNAL_HOME",
        "SCITEX_AGENTIC_JOURNAL_EXAMPLE_BUNDLE", "SCITEX_AGENTIC_JOURNAL_PROJECTS_DIR",
    )
    original = {key: os.environ.get(key) for key in keys}
    try:
        yield os
    finally:
        os.chdir(working_directory)
        for key, value in original.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


@pytest.fixture
def split_runner(tmp_path):
    """Capture stdout and stderr independently on all supported Click versions."""
    # Click 8.2 removed mix_stderr and always captures both streams.
    options = {}
    if "mix_stderr" in signature(CliRunner).parameters:
        options["mix_stderr"] = False
    env = {"SCITEX_AGENTIC_JOURNAL_HOME": str(tmp_path / "home")}
    return CliRunner(env=env, **options)


@pytest.fixture(params=["created", "written", "before", "after"])
def interrupt_save(request):
    """Kill only the child, observing real writes without replacing any calls."""
    from scitex_agentic_journal._records import write_record, write_text_atomic

    stage = request.param

    def interrupt(target, save):
        def observe(frame, event, arg):
            caller = frame.f_back
            if event == "return" and caller is not None:
                if frame.f_code is tempfile.mkstemp.__code__:
                    point = "created"
                elif (
                    frame.f_code is Path.open.__code__
                    and caller.f_code is Path.write_text.__code__
                ):
                    point = "created"
                    caller = caller.f_back
                elif frame.f_code is Path.write_text.__code__:
                    point = "written"
                else:
                    return
            elif event in ("c_call", "c_return"):
                caller = frame
                if arg is os.link or arg is os.replace:
                    point = "before" if event == "c_call" else "after"
                elif arg is os.fsync and event == "c_call":
                    point = "written"
                else:
                    return
            else:
                return
            if (
                point == stage
                and caller is not None
                and caller.f_code in (write_record.__code__, write_text_atomic.__code__)
                and caller.f_locals["path"] == target
            ):
                os.kill(os.getpid(), signal.SIGKILL)

        def child():
            sys.setprofile(observe)
            save()
            sys.setprofile(None)

        process = multiprocessing.get_context("fork").Process(target=child)
        process.start()
        process.join(timeout=10)
        if process.is_alive():
            process.kill()
            process.join()
            pytest.fail("Child timed out before the requested interruption")
        if process.exitcode != -signal.SIGKILL:
            pytest.fail(
                f"Did not interrupt {target.name} at {stage}: {process.exitcode}"
            )
        if target.exists() != (stage == "after"):
            pytest.fail(f"Unexpected publication state at {stage}")
        return stage

    return interrupt
