"""1.15.2: more recording formats in the scan (EGI MFF folders, Curry, NeuroElectrics, eXimia, Persyst, EGI binary)."""
import os

from eeg_studio.core import dataset as D
from eeg_studio.core import manifest as MF

# reader functions that exist in mne.io (MNE reading-raw-data reference)
MNE_READERS = {"read_raw_eeglab", "read_raw_brainvision", "read_raw_edf", "read_raw_bdf", "read_raw_fif", "read_raw_gdf",
               "read_raw_cnt", "read_raw_egi", "read_raw_curry", "read_raw_nedf", "read_raw_eximia", "read_raw_persyst"}


def test_every_format_names_a_real_mne_reader():
    assert {v[1] for v in D.SUPPORTED_FORMATS.values()} <= MNE_READERS
    for ext in (".mff", ".egi", ".cdt", ".nedf", ".nxe", ".lay", ".cnt", ".fif"):
        assert ext in D.SUPPORTED_FORMATS


def test_scan_lists_mff_folder_as_one_recording(tmp_path):
    for sub in ("sub-01", "sub-02"):
        mff = tmp_path / sub / f"{sub}_task-rest.mff"
        mff.mkdir(parents=True)
        (mff / "signal1.bin").write_bytes(b"x" * 10)
        (mff / "info.xml").write_text("<x/>")
    (tmp_path / "sub-03").mkdir()
    (tmp_path / "sub-03" / "sub-03_rest.nedf").write_bytes(b"x")
    st = D.detect_folder_structure(str(tmp_path))
    assert st["total_subjects"] == 3 and st["total_files"] == 3
    assert sorted(r["extension"] for fs in st["file_map"].values() for r in fs) == [".mff", ".mff", ".nedf"]
    assert D.detect_file_format(str(tmp_path / "sub-01" / "sub-01_task-rest.mff"))["reader_function"] == "read_raw_egi"


def test_manifest_hashes_a_folder_recording(tmp_path):
    d = tmp_path / "a.mff"
    d.mkdir()
    (d / "f.bin").write_bytes(b"abc")
    r = MF.file_record(str(d))
    assert r["size_bytes"] == 3 and len(r["sha256_first_mb"]) == 64 and "error" not in r
    (d / "f.bin").write_bytes(b"abcd")
    assert MF.file_record(str(d))["sha256_first_mb"] != r["sha256_first_mb"]
