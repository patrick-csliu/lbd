"""Decision 12 (plan 24, A7): the Writer warns about a network share on every system.
`lbd._durable.on_network_share` reads the mount table (Linux `/proc/mounts`, macOS `mount`) or
asks Windows (a `\\\\server\\share` path, a mapped drive); the tests give it a mount table."""

import io as _io
import subprocess
import sys

import numpy as np
import pytest

import lbd
from lbd import LBDWarning, _durable

WORDS = ("is on a network share: measuring there is not tested and a dropped connection can damage the file; "
         "measure into a local folder and copy it afterwards.")

LINUX_MOUNTS = """\
/dev/sda1 / ext4 rw,relatime 0 0
nas:/export/lab /mnt/lab nfs4 rw,relatime 0 0
//nas/share\\040with\\040space /mnt/smb\\040share cifs rw 0 0
tmpfs /mnt/lab/local tmpfs rw 0 0
"""

MAC_MOUNT = """\
/dev/disk3s1s1 on / (apfs, sealed, local, read-only, journaled)
//user@nas/share on /Volumes/share (smbfs, nodev, nosuid, mounted by user)
"""


@pytest.fixture()
def linux(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    real_open = open

    def fake_open(path, *a, **k):
        if str(path) == "/proc/mounts":
            return _io.StringIO(LINUX_MOUNTS)
        return real_open(path, *a, **k)

    monkeypatch.setattr("builtins.open", fake_open)


@pytest.fixture()
def mac(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, MAC_MOUNT, ""))


@pytest.mark.parametrize("path, network", [
    ("/mnt/lab/run1", True), ("/mnt/lab", True), ("/mnt/smb share/x", True),
    ("/mnt/lab/local/x", False), ("/home/me/data", False), ("/mnt/laboratory", False),
])
def test_linux_mounts(linux, path, network):
    assert _durable.on_network_share(path) is network


@pytest.mark.parametrize("path, network", [("/Volumes/share/run", True), ("/Users/me/data", False)])
def test_mac_mounts(mac, path, network):
    assert _durable.on_network_share(path) is network


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' own answer")
def test_windows_paths(tmp_path):
    assert _durable.on_network_share(r"\\server\share\data") is True
    assert _durable.on_network_share("//server/share/data") is True
    assert _durable.on_network_share(str(tmp_path)) is False


def test_unknown_is_a_local_folder(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr("builtins.open", lambda *a, **k: (_ for _ in ()).throw(OSError("no /proc")))
    assert _durable.on_network_share("/mnt/x") is False


def test_the_writer_warns_on_a_network_share(tmp_path, monkeypatch):
    monkeypatch.setattr(_durable, "on_network_share", lambda path: True)
    with pytest.warns(LBDWarning) as got:
        w = lbd.Writer(tmp_path / "m.lbd")
    assert str(got[0].message) == f"{tmp_path} {WORDS}"
    w.add_axis("x", np.arange(2.0))
    w.add_value("y", axes="x")
    w.close(stopped=True)


def test_the_writer_doesnt_warn_on_a_local_folder(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(_durable, "on_network_share", lambda path: seen.append(path) or False)
    lbd.Writer(tmp_path / "m.lbd")
    assert seen == [tmp_path]
