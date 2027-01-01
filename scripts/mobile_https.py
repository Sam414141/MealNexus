"""Run MealNexus on localhost and optionally serve HTTPS on the current Wi-Fi IP."""

import argparse
import ipaddress
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WIFI_ADDRESSES = """
$ErrorActionPreference = 'Stop'
$interfaces = Get-NetAdapter -Physical | Where-Object {
    $_.Status -eq 'Up' -and $_.NdisPhysicalMedium -in 1, 9
}
$addresses = Get-NetIPAddress -AddressFamily IPv4
Get-NetIPInterface -AddressFamily IPv4 |
    Where-Object { $_.InterfaceIndex -in $interfaces.ifIndex } |
    Sort-Object InterfaceMetric, InterfaceIndex |
    ForEach-Object {
        $index = $_.InterfaceIndex
        $addresses | Where-Object {
            $_.InterfaceIndex -eq $index -and $_.AddressState -eq 'Preferred' -and -not $_.SkipAsSource
        } |
            Select-Object -ExpandProperty IPAddress
    }
"""


def wifi_ip():
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", WIFI_ADDRESSES],
        check=True, capture_output=True, text=True, timeout=25,
    )
    for line in result.stdout.splitlines():
        try:
            address = ipaddress.IPv4Address(line.strip())
        except ipaddress.AddressValueError:
            continue
        if not (address.is_link_local or address.is_loopback or address.is_unspecified):
            return str(address)
    return None


def start_api(args, lan_origin, processes):
    with socket.socket() as probe:
        probe.settimeout(1)
        if probe.connect_ex(("127.0.0.1", args.api_port)) == 0:
            raise RuntimeError(f"API port {args.api_port} is already in use.")
    local_origin = f"http://127.0.0.1:{args.local_port}"
    origins = [local_origin, f"http://localhost:{args.local_port}"]
    if lan_origin:
        origins.append(lan_origin)
    api_env = dict(
        os.environ, CORS_ORIGINS=",".join(origins),
        PASSWORD_RESET_ORIGIN=lan_origin or local_origin,
    )
    api_env.setdefault("MEAL_SCHEDULER_ENABLED", "1")
    # Uvicorn's explicit socket uses SO_REUSEADDR so Windows can restart the
    # listener while connections from the previous Wi-Fi IP are in TIME_WAIT.
    server_code = """
import sys
import threading
import uvicorn
config = uvicorn.Config(
    'app.main:app', host='127.0.0.1', port=int(sys.argv[1]),
    proxy_headers=True, forwarded_allow_ips='127.0.0.1',
)
server = uvicorn.Server(config)

def stop_when_launcher_closes():
    sys.stdin.buffer.read(1)
    server.should_exit = True

threading.Thread(target=stop_when_launcher_closes, daemon=True).start()
with config.bind_socket() as listener:
    server.run(sockets=[listener])
"""
    api = subprocess.Popen(
        [sys.executable, "-c", server_code, str(args.api_port)],
        cwd=ROOT / "backend", env=api_env, stdin=subprocess.PIPE,
    )
    processes.append(api)
    deadline = time.monotonic() + 45
    while api.poll() is None and time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", args.api_port), timeout=1):
                break
        except OSError:
            time.sleep(0.25)
    else:
        raise RuntimeError("The API did not start. Check the backend output.")


def start_frontend(node, host, port, api_port, tls):
    web_env = dict(
        os.environ, VITE_API_BASE_URL="/api", MEALNEXUS_LAN_PROXY=f"http://127.0.0.1:{api_port}",
    )
    web_env.pop("MEALNEXUS_LAN_CERT", None)
    web_env.pop("MEALNEXUS_LAN_KEY", None)
    if tls:
        cert, key = tls
        web_env.update(MEALNEXUS_LAN_CERT=str(cert), MEALNEXUS_LAN_KEY=str(key))
    return subprocess.Popen(
        [node, "node_modules/vite/bin/vite.js", "--host", host, "--port", str(port)],
        cwd=ROOT / "frontend", env=web_env,
    )


def issue_certificate(ip, tls_dir, mkcert):
    cert = tls_dir / "preview.pem"
    key = tls_dir / "preview-key.pem"
    subprocess.run(
        [mkcert, "-cert-file", str(cert), "-key-file", str(key), ip], check=True, timeout=30,
    )
    return cert, key


def stop_preview(processes):
    for process in processes:
        if process.stdin is not None:
            # The Windows venv redirector can leave its Python child listening if terminated.
            process.stdin.close()
        elif process.poll() is None:
            process.terminate()
    for process in processes:
        try:
            process.wait(timeout=25)
        except subprocess.TimeoutExpired:
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10, check=False,
            )
            process.wait(timeout=5)
    processes.clear()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local-only", action="store_true", help="serve localhost without Wi-Fi or mkcert")
    parser.add_argument("--local-port", type=int, default=5173, help="localhost HTTP port (default: 5173)")
    parser.add_argument("--port", type=int, default=5174, help="Wi-Fi HTTPS port (default: 5174)")
    parser.add_argument("--api-port", type=int, default=8002, help="loopback API port (default: 8002)")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("This launcher requires Windows.")
    ports = [args.local_port, args.api_port] if args.local_only else [args.local_port, args.port, args.api_port]
    if any(not 1 <= port <= 65535 for port in ports) or len(set(ports)) != len(ports):
        parser.error("Choose distinct ports between 1 and 65535.")
    mkcert = shutil.which("mkcert")
    node = shutil.which("node")
    if not node:
        parser.error("Install Node.js and make sure it is on PATH.")
    if not args.local_only and not mkcert:
        parser.error("Install mkcert for Wi-Fi HTTPS, or use --local-only.")
    if not (ROOT / "frontend/node_modules/vite/bin/vite.js").is_file():
        parser.error("Run npm.cmd ci in frontend before starting the preview.")

    local_processes = []
    network_processes = []
    current_ip = None
    with tempfile.TemporaryDirectory(prefix="mealnexus-preview-") as directory:
        try:
            while True:
                ip = None if args.local_only else wifi_ip()
                if not network_processes or ip != current_ip:
                    origin = f"https://{ip}:{args.port}" if ip else None
                    tls = issue_certificate(ip, Path(directory), mkcert) if ip else None
                    stop_preview(network_processes)
                    start_api(args, origin, network_processes)
                    if not local_processes:
                        local_processes.append(start_frontend(node, "127.0.0.1", args.local_port, args.api_port, None))
                        print(f"Local demo: http://127.0.0.1:{args.local_port}", flush=True)
                    if ip:
                        network_processes.append(start_frontend(node, ip, args.port, args.api_port, tls))
                        print(f"Mobile preview: {origin}", flush=True)
                    elif not args.local_only:
                        print("Waiting for Wi-Fi. The localhost demo is available.", flush=True)
                    current_ip = ip
                if any(process.poll() is not None for process in local_processes + network_processes):
                    raise RuntimeError("A preview server exited. Check the output and confirm both ports are free.")
                time.sleep(5)
        except KeyboardInterrupt:
            return 0
        except (OSError, RuntimeError, subprocess.SubprocessError) as error:
            print(f"Could not run the mobile preview: {error}", file=sys.stderr)
            return 1
        finally:
            stop_preview(network_processes)
            stop_preview(local_processes)


if __name__ == "__main__":
    raise SystemExit(main())
