"""Update 10: preprocessing runs in the standard order, and the order is part of the resume fingerprint."""
from eeg_studio.core import dataset
from eeg_studio.core.config import PipelineConfig, PREPROCESSING_CHOICES, PREPROC_ORDER_VERSION


class FakeRaw:
    def __init__(self, sfreq=500.0):
        self.info = {"sfreq": sfreq}
        self.ch_names = ["Fz", "Cz"]
        self.calls = []

    def pick_types(self, **kw): self.calls.append("pick_eeg")
    def notch_filter(self, **kw): self.calls.append("notch")
    def filter(self, *a, **kw): self.calls.append("bandpass")
    def resample(self, sfreq, **kw): self.calls.append("resample"); self.info["sfreq"] = sfreq
    def interpolate_bads(self, **kw): self.calls.append("interpolate_bads")
    def set_eeg_reference(self, *a, **kw): self.calls.append("rereference")


def _report(**over):
    r = dict(original_sfreq=500.0, current_highpass=0.0, current_lowpass=250.0, n_bads=1, bads=["Cz"],
             has_custom_ref=False, line_freq=50.0, line_ratio=9.0, line_noise_present=True,
             needs_resample=True, needs_highpass=True, needs_lowpass=True)
    r.update(over)
    return r


def _run(monkeypatch, cfg, rep, sfreq=500.0):
    monkeypatch.setattr(dataset, "inspect_preprocessing", lambda raw, c: rep)
    raw = FakeRaw(sfreq)
    out = dataset.smart_preprocess(raw, cfg)
    return raw, out


def test_standard_order(monkeypatch):
    raw, _ = _run(monkeypatch, PipelineConfig(), _report())
    assert raw.calls == ["pick_eeg", "notch", "bandpass", "resample", "interpolate_bads", "rereference"]


def test_choices_listed_in_run_order():
    assert list(PREPROCESSING_CHOICES) == ["pick_eeg", "notch", "bandpass", "resample", "interpolate_bads", "rereference"]


def test_notch_skipped_when_not_below_nyquist(monkeypatch):
    cfg = PipelineConfig()
    raw, (_, applied, skipped, _) = _run(monkeypatch, cfg, _report(original_sfreq=100.0), sfreq=100.0)
    assert "notch" not in raw.calls
    assert any("Notch" in s for s in skipped)


def test_fingerprint_depends_on_order_version(monkeypatch):
    from eeg_studio.core import config
    a = PipelineConfig().fingerprint()
    monkeypatch.setattr(config, "PREPROC_ORDER_VERSION", PREPROC_ORDER_VERSION + 1)
    assert PipelineConfig().fingerprint() != a
