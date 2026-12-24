"""Start one localhost-only MLX server, probe it, then leave it available until Ctrl+C."""

import os
import socket
import subprocess
import sys
import time

from prepare_model import MODEL, ROOT, check

from investment_chamber.local_probe import request


def serve():
    os.chdir(ROOT)
    python = ROOT / ".venv-mlx/bin/python"
    if not python.exists():
        raise SystemExit("Install the MLX runtime first. See README.md.")
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", 8080))
        except PermissionError as exc:
            raise SystemExit(
                "Permission denied opening localhost:8080. Check sandbox restrictions."
            ) from exc
        except OSError as exc:
            raise SystemExit(
                "Port 8080 is busy. Stop the existing server before starting a new one."
            ) from exc
    check()
    model = str(MODEL)
    env = dict(os.environ, HF_HUB_OFFLINE="1", HF_HOME=str(ROOT / "models/.hf"))
    subprocess.run(
        [python, "-c", "import mlx.core as mx; print(mx.device_info())"], check=True, env=env
    )
    print("Starting MLX on 127.0.0.1:8080. Model loading can take several minutes.", flush=True)
    proc = subprocess.Popen(
        [
            python,
            "-m",
            "mlx_vlm.server",
            "--model",
            model,
            "--host",
            "127.0.0.1",
            "--port",
            "8080",
            "--max-num-seqs",
            "1",
            "--prefill-step-size",
            "256",
            "--max-tokens",
            "256",
        ],
        env=env,
    )
    try:
        for _ in range(360):
            if proc.poll() is not None:
                raise SystemExit("MLX server stopped during startup. See the error above.")
            try:
                info = request("http://127.0.0.1:8080/health", timeout=3)
            except (OSError, ValueError):
                time.sleep(2)
                continue
            if info.get("model_ready"):
                break
            if info.get("preload_failures") and not info.get("preload_in_progress"):
                raise SystemExit(str(info["preload_failures"]))
            time.sleep(2)
        else:
            raise SystemExit("Timed out loading Qwen.")
        test = subprocess.run(
            [
                sys.executable,
                "-m",
                "investment_chamber.local_probe",
                "--model",
                model,
                "--base",
                "http://127.0.0.1:8080/v1",
            ],
            check=False,
        )
        print("Checks passed." if not test.returncode else "Some checks failed. See output above.")
        print("Press Ctrl+C to stop the local server.", flush=True)
        return proc.wait()
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


if __name__ == "__main__":
    try:
        sys.exit(serve())
    except KeyboardInterrupt:
        pass
