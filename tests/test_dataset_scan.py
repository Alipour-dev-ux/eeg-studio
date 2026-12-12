"""Dataset scanning: subjects, conditions (EC/EO), companion files, nested folders, unit selection."""
import os
import time

from eeg_studio.core.dataset import (detect_folder_structure, parse_recording_name, select_units, unit_id,
                                     units_from_files)


def _touch(p):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'wb').close()


def _lemon(root, subjects=('010002', '010003'), conds=('EC', 'EO'), sub='Preprocessed/set1'):
    for s in subjects:
        for c in conds:
            _touch(os.path.join(root, sub, f'sub-{s}_{c}.set'))
            _touch(os.path.join(root, sub, f'sub-{s}_{c}.fdt'))


def test_flat_lemon_files_are_one_subject_with_two_conditions(tmp_path):
    _lemon(str(tmp_path), sub='')
    got = detect_folder_structure(str(tmp_path))
    assert got['subjects'] == ['010002', '010003']            # NOT 'sub-010002_EC', 'sub-010002_EO', ...
    assert got['conditions'] == ['EC', 'EO']
    assert got['total_files'] == 4                            # .fdt companions are not recordings
    assert got['condition_counts'] == {'EC': 2, 'EO': 2}
    assert got['missing_companions'] == [] and got['orphans'] == []
    assert got['structure_type'] == 'flat'
    assert [r['condition'] for r in got['file_map']['010002']] == ['EC', 'EO']


def test_nested_preprocessed_folder_is_found_from_the_parent(tmp_path):
    _lemon(str(tmp_path))
    got = detect_folder_structure(str(tmp_path))              # user points at the top folder
    assert got['total_subjects'] == 2 and got['total_files'] == 4
    assert got['preprocessed_files'] == 4                     # 'Preprocessed' in the path is reported
    assert got['structure_type'] == 'nested'
    assert all(r['kind'] == 'preprocessed' for fs in got['file_map'].values() for r in fs)


def test_set_without_fdt_and_orphan_fdt_are_reported(tmp_path):
    _lemon(str(tmp_path), subjects=('01',))
    os.remove(tmp_path / 'Preprocessed' / 'set1' / 'sub-01_EO.fdt')
    _touch(str(tmp_path / 'Preprocessed' / 'set1' / 'sub-09_EC.fdt'))
    got = detect_folder_structure(str(tmp_path))
    assert [(os.path.basename(p), m) for p, m in got['missing_companions']] == [('sub-01_EO.set', ['.fdt'])]
    assert [os.path.basename(o) for o in got['orphans']] == ['sub-09_EC.fdt']
    assert got['total_files'] == 2                            # the orphan .fdt is not a recording


def test_brainvision_companions(tmp_path):
    _touch(str(tmp_path / 'sub-01' / 'RSEEG' / 'sub-01.vhdr'))
    _touch(str(tmp_path / 'sub-01' / 'RSEEG' / 'sub-01.eeg'))
    got = detect_folder_structure(str(tmp_path))
    assert got['structure_type'] == 'bids' and got['total_files'] == 1
    assert got['file_map']['01'][0]['missing_companions'] == ['.vmrk']


def test_bids_session_task_and_folder_conditions(tmp_path):
    _touch(str(tmp_path / 'sub-01' / 'ses-1' / 'eeg' / 'sub-01_ses-1_task-rest_eeg.edf'))
    _touch(str(tmp_path / 'EO' / 'S5.set'))
    _touch(str(tmp_path / 'EC' / 'S5.set'))
    got = detect_folder_structure(str(tmp_path))
    assert got['subjects'] == ['01', 'S5']
    assert got['file_map']['01'][0]['condition'] == 'ses-1_task-rest'       # BIDS entities are labels too
    assert sorted(r['condition'] for r in got['file_map']['S5']) == ['EC', 'EO']


def test_parse_names(tmp_path):
    root = str(tmp_path)
    p = parse_recording_name(os.path.join(root, 'sub-010002_EC.set'), root)
    assert (p['subject'], p['condition']) == ('010002', 'EC')
    p = parse_recording_name(os.path.join(root, 'sub-A1_eyes-closed.set'), root)
    assert (p['subject'], p['condition']) == ('A1', 'EC')
    p = parse_recording_name(os.path.join(root, 'patient7_eo.edf'), root)
    assert (p['subject'], p['condition']) == ('patient7', 'EO')
    p = parse_recording_name(os.path.join(root, 'plain.edf'), root)
    assert (p['subject'], p['condition']) == ('plain', '')
    assert unit_id('01', 'EC') == '01_EC' and unit_id('01', '') == '01'


def test_select_units_conditions(tmp_path):
    _lemon(str(tmp_path), subjects=('01', '02'))
    os.remove(tmp_path / 'Preprocessed' / 'set1' / 'sub-02_EO.set')
    fm = detect_folder_structure(str(tmp_path))['file_map']
    units, problems = select_units(fm, ['01', '02'], [])              # all labels
    assert [u['uid'] for u in units] == ['01_EC', '01_EO', '02_EC'] and not problems
    units, problems = select_units(fm, ['01', '02'], ['EO'])
    assert [u['uid'] for u in units] == ['01_EO']
    assert problems == [{'subject': '02', 'message': 'no recording with label EO (found: EC)'}]
    units, _ = select_units(fm, ['01'], ['ec'])                         # case-insensitive
    assert [u['uid'] for u in units] == ['01_EC']


def test_duplicate_recordings_prefer_preprocessed_and_warn(tmp_path):
    _touch(str(tmp_path / 'raw' / 'sub-01_EC.set'))
    _touch(str(tmp_path / 'Preprocessed' / 'sub-01_EC.set'))
    fm = detect_folder_structure(str(tmp_path))['file_map']
    units, _ = select_units(fm, ['01'], ['EC'])
    assert len(units) == 1 and 'Preprocessed' in units[0]['file']['file_path']
    assert '2 recordings' in units[0]['warning']


def test_single_unlabeled_recording_is_used_with_warning(tmp_path):
    _touch(str(tmp_path / 'sub-01.edf'))
    fm = detect_folder_structure(str(tmp_path))['file_map']
    units, problems = select_units(fm, ['01'], ['EC'])
    assert units[0]['uid'] == '01' and 'not found' in units[0]['warning'] and not problems


def test_empty_and_missing(tmp_path):
    assert detect_folder_structure(str(tmp_path))['total_subjects'] == 0
    try:
        detect_folder_structure(str(tmp_path / 'nope'))
        raise AssertionError('expected FileNotFoundError')
    except FileNotFoundError:
        pass


def test_scan_is_fast_on_big_tree(tmp_path):
    for i in range(300):
        _touch(str(tmp_path / f'sub-{i:04d}' / 'eeg' / f'sub-{i:04d}_EC.set'))
        _touch(str(tmp_path / f'sub-{i:04d}' / 'eeg' / f'sub-{i:04d}_EC.fdt'))
    t = time.time()
    got = detect_folder_structure(str(tmp_path))
    assert got['total_subjects'] == 300 and got['total_files'] == 300
    assert time.time() - t < 2.0


def test_labels_are_generic_not_only_ec_eo(tmp_path):
    for sub in ('S01', 'S02'):
        for lab in ('pre', 'post'):
            _touch(str(tmp_path / f'{sub}_{lab}_eeg.edf'))
        _touch(str(tmp_path / f'{sub}_memory.edf'))
    got = detect_folder_structure(str(tmp_path))
    assert got['subjects'] == ['S01', 'S02']
    assert got['conditions'] == ['memory', 'post', 'pre']          # 'eeg' is noise; labels come from the names
    assert got['formats'] == {'EDF': 6}
    units, _ = select_units(got['file_map'], ['S01'], ['post', 'memory'])
    assert [u['uid'] for u in units] == ['S01_memory', 'S01_post']


def test_token_in_every_file_is_not_a_label(tmp_path):
    for s in ('01', '02'):
        _touch(str(tmp_path / f'sub-{s}_task-rest_eeg.edf'))
    got = detect_folder_structure(str(tmp_path))
    assert got['conditions'] == [] and got['file_map']['01'][0]['condition'] == ''
    assert [u['uid'] for u in select_units(got['file_map'], ['01', '02'], [])[0]] == ['01', '02']


def test_units_from_explicit_files(tmp_path):
    _lemon(str(tmp_path), subjects=('01', '02'), sub='')
    st = detect_folder_structure(str(tmp_path))
    units, problems = units_from_files(st, ['sub-01_EO.set', 'sub-02_EC.set', 'nope.set'])
    assert [u['uid'] for u in units] == ['01_EO', '02_EC']
    assert problems[0]['message'].startswith('selected file not found')
