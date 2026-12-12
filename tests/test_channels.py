"""Common healthy channel set across recordings."""
import pytest

from eeg_studio.core import channels as CH


def _unit(uid):
    return {"uid": uid, "subject": uid, "condition": "", "file": {"file_path": f"{uid}.set"}}


def _reader(table):
    def read(path, check_signal=False):
        return table[path[:-4]]
    return read


def test_common_is_intersection_of_present_and_healthy_in_first_recording_order():
    table = {
        "a": {"names": ["Fz", "Cz", "Pz", "O1", "O2"], "bads": [], "flat": []},
        "b": {"names": ["O2", "Pz", "Cz", "Fz"], "bads": [], "flat": []},                   # lacks O1
        "c": {"names": ["Fz", "Cz", "Pz", "O1", "O2"], "bads": ["Pz"], "flat": []},          # Pz marked bad
        "d": {"names": ["Fz", "Cz", "Pz", "O1", "O2"], "bads": [], "flat": ["O2"]},          # O2 dead
    }
    rep = CH.audit_channels([_unit(u) for u in "abcd"], True, reader=_reader(table))
    assert rep["common"] == ["Fz", "Cz"]
    assert rep["counts"]["Pz"] == 3 and rep["counts"]["O1"] == 3
    assert dict(rep["limiting"]) == {"b": 1, "c": 1, "d": 1}              # who removed what
    assert rep["status"]["b"]["O1"] == "missing" and rep["status"]["c"]["Pz"] == "bad"
    assert rep["status"]["d"]["O2"] == "flat"
    lines = CH.describe(rep)
    assert any("Common healthy channels: 2" in ln for ln in lines)


def test_unreadable_recording_does_not_empty_the_set():
    table = {"a": {"names": ["Fz", "Cz"], "bads": [], "flat": []}}
    rep = CH.audit_channels([_unit("a"), _unit("broken")], False, reader=_reader(table))
    assert rep["common"] == ["Fz", "Cz"] and "broken" in rep["errors"] and rep["n_inspected"] == 1


def test_write_audit_files(tmp_path):
    table = {"a": {"names": ["Fz", "Cz"], "bads": [], "flat": []}, "b": {"names": ["Fz"], "bads": [], "flat": []}}
    rep = CH.audit_channels([_unit("a"), _unit("b")], False, reader=_reader(table))
    CH.write_audit(str(tmp_path), rep)
    text = (tmp_path / "channel_audit.csv").read_text()
    assert text.splitlines()[0] == "recording,Fz,Cz" and "b,ok,missing" in text and "COMMON,used,-" in text
    assert (tmp_path / "common_channels.json").exists()


def test_restrict_channels_and_key():
    class R:
        ch_names = ["A", "B", "C"]

        def pick(self, names):
            self.ch_names = [n for n in self.ch_names if n in names]

        def reorder_channels(self, names):
            self.ch_names = list(names)

    r = CH.restrict_channels(R(), ["C", "A"])
    assert r.ch_names == ["C", "A"]
    with pytest.raises(RuntimeError, match="missing channels"):
        CH.restrict_channels(R(), ["A", "Z"])
    assert CH.channel_set_key(["A", "B"]) != CH.channel_set_key(["B", "A"]) and CH.channel_set_key([]) is None
