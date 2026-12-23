"""Expose the shared portal and API on loopback and private IPv4 interfaces."""

import os
import socket
from contextlib import ExitStack
from ipaddress import IPv4Address, IPv4Network

import psutil
import uvicorn

PRIVATE_NETWORKS = tuple(
    IPv4Network(block) for block in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)


def gateway_hosts():
    hosts = {"127.0.0.1"}
    if os.getenv("GATEWAY_LOCAL_ONLY") == "1":
        return sorted(hosts)
    stats = psutil.net_if_stats()
    for name, addresses in psutil.net_if_addrs().items():
        if name in stats and not stats[name].isup:
            continue
        for address in addresses:
            if address.family == socket.AF_INET and any(
                IPv4Address(address.address) in network for network in PRIVATE_NETWORKS
            ):
                hosts.add(address.address)
    return sorted(hosts)


def serve():
    config = uvicorn.Config("backend.main:app", port=8000, proxy_headers=False)
    with ExitStack() as stack:
        sockets = []
        for host in gateway_hosts():
            sock = stack.enter_context(
                socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            )
            if os.name == "nt":
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((host, config.port))
            except OSError as exc:
                if host == "127.0.0.1":
                    raise
                print(f"Cannot listen on {host}: {exc}", flush=True)
                continue
            sockets.append(sock)
            url = f"http://{host}:{config.port}"
            print(f"Portal {url}    API {url}/v1", flush=True)
        if len(sockets) > 1:
            print("LAN HTTP is unencrypted. Use only on trusted networks.", flush=True)
        uvicorn.Server(config).run(sockets=sockets)
