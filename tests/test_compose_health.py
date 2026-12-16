"""Readiness lifecycle in an isolated, disposable GitHub Actions Compose project."""
import os
from pathlib import Path
import subprocess
import time
import uuid

import pytest


@pytest.mark.skipif(os.getenv("GITHUB_ACTIONS") != "true", reason="Docker lifecycle runs in GitHub Actions")
def test_compose_readiness_failure_and_recovery():
    root = Path(__file__).resolve().parents[1]
    project = "cm-readiness-" + uuid.uuid4().hex[:12]
    env = dict(os.environ, DB_NAME="cinematch_probe", DB_USER="cinematch_probe",
               DB_PASSWORD="isolated_ci_only", TMDB_TOKEN="")
    compose = ["docker", "compose", "--env-file", "/dev/null", "--project-name", project]

    def run(args, *, check=True, timeout=240):
        result = subprocess.run(args, cwd=root, env=env, capture_output=True, text=True, timeout=timeout)
        if check:
            assert result.returncode == 0, result.stdout + result.stderr
        return result

    def wait_health(container, expected):
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            result = run(["docker", "inspect", "--format", "{{.State.Health.Status}}", container])
            if result.stdout.strip() == expected:
                return
            time.sleep(2)
        pytest.fail("Container did not become " + expected)

    try:
        run(compose + ["up", "--build", "--detach", "--wait", "--wait-timeout", "120"])
        container = run(compose + ["ps", "--quiet", "app"]).stdout.strip()
        assert container
        probe = compose + ["exec", "-T", "app", "python", "-m", "app.healthcheck"]
        wait_health(container, "healthy")
        run(probe)
        print("Compose readiness: healthy; probe exit 0")

        run(compose + ["stop", "db"])
        wait_health(container, "unhealthy")
        assert run(probe, check=False).returncode == 1
        # Check the real API's safe response, not only Docker's status.
        verify_503 = """import json
import urllib.request
import urllib.error
try:
    urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=8)
except urllib.error.HTTPError as error:
    assert error.code == 503
    assert json.load(error)['error'] == 'database_unavailable'
else:
    raise AssertionError('Expected HTTP 503')
"""
        run(compose + ["exec", "-T", "app", "python", "-c", verify_503])
        print("Compose readiness: database stopped; unhealthy; HTTP 503; probe exit 1")

        run(compose + ["start", "db"])
        wait_health(container, "healthy")
        run(probe)
        print("Compose readiness: database restored; healthy; probe exit 0")
    finally:
        # This command targets only the UUID-named project created above.
        # No user/production Compose project or pre-existing volume is touched.
        cleanup = run(compose + ["down", "--volumes", "--remove-orphans"], check=False)
        assert cleanup.returncode == 0, cleanup.stdout + cleanup.stderr
