import argparse
import ftplib
import io
import json
import secrets
import socket
import subprocess
import tempfile
import time
from pathlib import Path


parser = argparse.ArgumentParser()
parser.add_argument("image")
parser.add_argument("--sudo", action="store_true")
args = parser.parse_args()

prefix = ["sudo", "docker"] if args.sudo else ["docker"]
name = "ftp-regression-" + secrets.token_hex(4)
password = secrets.token_urlsafe(24)


def docker(*command):
    return subprocess.check_output(
        prefix + list(command),
        text=True,
        timeout=60
    ).strip()


def check_running():
    state = json.loads(
        docker("inspect", "-f", "{{json .State}}", name)
    )
    assert state["Running"], state
    assert not state["OOMKilled"], state


def test_connections(ip, mode, count):
    for i in range(count):
        with socket.create_connection((ip, 21), timeout=5) as s:
            if mode == "banner":
                with s.makefile("rb") as stream:
                    assert stream.readline().startswith(b"220")

        if (i + 1) % 20 == 0:
            check_running()
            print(mode, i + 1, "/", count, flush=True)

        time.sleep(1)

    check_running()
    print("PASS:", mode, flush=True)


def test_ftp(ip):
    for i in range(5):
        with ftplib.FTP() as ftp:
            ftp.connect(ip, 21, timeout=5)
            ftp.login("ftpuser", password)
            ftp.trust_server_pasv_ipv4_address = False

            assert "canary.log" in ftp.nlst()

            data = io.BytesIO()
            ftp.retrbinary("RETR canary.log", data.write)
            assert data.getvalue() == b"FTP regression test\n"

            try:
                ftp.storbinary(
                    "STOR forbidden.txt",
                    io.BytesIO(b"test")
                )
            except ftplib.error_perm as error:
                assert str(error).startswith(("550", "553"))
            else:
                raise RuntimeError("Upload unexpectedly allowed")

            ftp.quit()

        check_running()
        print("PASS: FTP session", i + 1, flush=True)


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    logs = root / "logs"
    logs.mkdir(mode=0o755)

    fixture = logs / "canary.log"
    fixture.write_text("FTP regression test\n")
    fixture.chmod(0o644)

    envfile = root / "ftp.env"
    envfile.touch(mode=0o600)
    envfile.write_text(
        f"FTP_USER=ftpuser\nFTP_PASSWORD={password}\n"
    )

    try:
        docker(
            "run", "-d",
            "--name", name,
            "--init=false",
            "--pull=never",
            "--memory=128m",
            "--network", "bridge",
            "--env-file", str(envfile),
            "--mount",
            f"type=bind,source={logs},target=/var/ftp,readonly",
            args.image
        )

        assert docker(
            "exec", name, "cat", "/proc/1/comm"
        ) == "tini"

        print("PASS: Tini is PID 1", flush=True)

        docker(
            "exec", name, "grep", "-Fx",
            "write_enable=NO", "/etc/vsftpd.conf"
        )

        ip = docker(
            "inspect", "-f",
            "{{.NetworkSettings.Networks.bridge.IPAddress}}",
            name
        )

        assert ip

        for attempt in range(30):
            check_running()
            try:
                with socket.create_connection((ip, 21), timeout=2):
                    break
            except OSError:
                time.sleep(1)
        else:
            raise RuntimeError("FTP startup timeout")

        print("PASS: FTP startup", flush=True)

        test_connections(ip, "connect-close", 120)
        test_connections(ip, "banner", 20)
        test_ftp(ip)
        check_running()

        print("PASS: All FTP regression tests", flush=True)

    finally:
        subprocess.run(
            prefix + ["rm", "-f", name],
            stdout=subprocess.DEVNULL,
            check=True
        )
