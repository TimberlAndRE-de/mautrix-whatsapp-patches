"""Exercise upload/pull on an ephemeral loopback-only registry, never GHCR."""
import secrets
import subprocess
import time

from candidate import IMAGE, TAG, output, require, run, smoke

REGISTRY = "registry:3@sha256:b16f50434f3fc0f545c4b340b166b0d80f229c027859729bff1407396d006586"


if __name__ == "__main__":
    image_id = output("docker", "image", "inspect", IMAGE, "--format", "{{.Id}}")
    # Bind only the Docker daemon's loopback, also inside Docker Desktop's VM.
    address = f"127.0.0.1:{49152 + secrets.randbelow(16384)}"
    cid = output("docker", "run", "--rm", "-d", "--network=host",
                 "-e", f"REGISTRY_HTTP_ADDR={address}", "-e", "REGISTRY_HTTP_DEBUG_ADDR=127.0.0.1:0", REGISTRY)
    try:
        for attempt in range(30):
            logs = subprocess.check_output(["docker", "logs", cid], stderr=subprocess.STDOUT, text=True)
            if "listening on " + address in logs:
                break
            time.sleep(1)
        else:
            raise RuntimeError("Registry not ready")
        local = f"{address}/candidate:{TAG}"
        run("docker", "tag", image_id, local)
        run("docker", "push", "--platform=linux/amd64", local)
        run("docker", "image", "rm", local)
        run("docker", "pull", "--platform=linux/amd64", local)
        require(smoke(local) == image_id, "Registry round trip changed the tested image")
        run("docker", "image", "rm", local)
    finally:
        run("docker", "stop", cid)
