"""The folder with the evidence files, used by many people at the same time."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.core.storage import LocalObjectStorage, StorageError


def test_folders_come_and_go_while_others_save(tmp_path):
    store = LocalObjectStorage(str(tmp_path))

    def work(n: int) -> bytes:
        key = f"cases/{n // 8}/reports/{n}.pdf"
        store.save(key, str(n).encode())
        data = store.open(key).getvalue()
        if n % 8:
            store.delete(key)
        return data

    with ThreadPoolExecutor(8) as pool:
        assert list(pool.map(work, range(600))) == [str(n).encode() for n in range(600)]
    assert all(store.exists(f"cases/{n // 8}/reports/{n}.pdf") for n in range(0, 600, 8))


def test_an_empty_folder_goes_and_a_used_one_stays(tmp_path):
    store = LocalObjectStorage(str(tmp_path))
    store.save("cases/1/a.txt", b"a")
    store.save("cases/1/b.txt", b"b")
    store.delete("cases/1/a.txt")
    assert store.open("cases/1/b.txt").getvalue() == b"b"
    store.delete("cases/1/b.txt")
    assert not os.path.exists(tmp_path / "cases" / "1")


@pytest.mark.parametrize("key", ["..", "../x", "a/../../x", "a\\..\\..\\x", ""])
def test_no_key_leads_out_of_the_storage(tmp_path, key):
    with pytest.raises(StorageError):
        LocalObjectStorage(str(tmp_path / "store"))._path(key)


@pytest.mark.skipif(os.name != "nt", reason="drive letters exist on Windows only")
def test_a_drive_letter_does_not_lead_out_of_the_storage(tmp_path):
    with pytest.raises(StorageError):
        LocalObjectStorage(str(tmp_path))._path("Z:/x")
