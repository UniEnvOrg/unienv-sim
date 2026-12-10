import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages/unienv-sim-collection/benchmarks"))
from _measure import ASSET, MODES, growth, measure
from benchmark_refpolicy import compare


def test_timed_repeats_reset_and_use_one_explicit_sync_each():
    events, fences = [], []

    def reset(mode):
        events.append(mode)
        def step():
            events.append('step')
            return mode, len(events), ('action', 'observation', 'reward', 'flags', 'info')

        return step, lambda: events.append('status')

    def clock():
        events.append('clock')
        return len(events) * 1_000

    def sample():
        events.append('sample')
        return {'rss_bytes': 10, 'vram_bytes': None}

    def sync(outputs):
        fences.append(outputs)
        if outputs is not None:
            # The final result is passed directly, not represented by policy state.
            assert outputs[1] + int(events[-1] == 'clock') == len(events) and outputs[2][-1] == 'info'
        events.append('sync')

    out = measure(reset, sync, sample,
                  argparse.Namespace(warmup=2, steps=5, runs=2), clock=clock)
    assert fences.count(None) == 2 * 3  # pre-repeat and pre-memory reset fences only
    for mode in MODES:
        row = out[mode]
        assert row['median_us_per_step'] == 1.4
        assert len(row['samples_us_per_step']) == 2
        assert row['memory']['vram_bytes']['peak_delta_bytes'] is None
        assert row['memory']['rss_bytes']['peak_delta_bytes'] == 0
    for i, event in enumerate(events):
        if event == 'status':
            assert events[i - 9:i] == ['sync', 'clock', *(['step'] * 5), 'sync', 'clock']


def test_growth_keeps_plateau_separate_and_does_not_guess_missing_counters():
    assert growth([0, 100, 100, 100, 100, 100], 2, 10) == {
        'peak_delta_bytes': 100, 'growth_bytes_per_step': 0, 'suspected_growth': False}
    assert growth([0, 10, 20, 30, 40, 50], 2, 10) == {
        'peak_delta_bytes': 50, 'growth_bytes_per_step': 1, 'suspected_growth': True}
    assert growth([None] * 6, 2, 10)['suspected_growth'] is None


def test_compare_only_measured_matched_cells_never_open_joint():
    def row(stack, policy, device, size, us):
        return {'stack': stack, 'device': device, 'policy': policy, 'envs': size, 'asset': ASSET, 'status': 'measured',
                    'modes': {mode: {'median_us_per_step': us} for mode in MODES}}

    baseline = row('legacy', 'goto', 'cuda:0', 64, 10)
    matched = row('current', 'goto', 'cuda:0', 64, 5)
    wrong_device = row('current', 'goto', 'cpu', 64, 5)
    wrong_size = row('current', 'goto', 'cuda:0', 1024, 5)
    open_joint = row('current', 'open_joint', 'cuda:0', 64, 5)
    override = {**matched, 'asset': '/tmp/custom.xml'}
    pick_legacy = row('legacy', 'pickplace', 'cuda:0', 64, 20)
    pick_current = row('current', 'pickplace', 'cuda:0', 64, 4)
    compare([baseline, matched, wrong_device, wrong_size, open_joint, override, pick_legacy, pick_current])
    assert matched['vs_legacy'] == {'status': 'matched_fixture', 'basis': 'fixed_horizon_tick_cost',
                                    'speedup': dict.fromkeys(MODES, 2)}
    assert override['vs_legacy']['status'] == 'not_comparable'
    assert 'speedup' not in override['vs_legacy']
    assert pick_current['vs_legacy']['basis'] == 'fixed_horizon_tick_cost'
    assert pick_current['vs_legacy']['task_work'] == 'unequal'
    assert pick_current['vs_legacy']['speedup'] == dict.fromkeys(MODES, 5)
    assert open_joint['vs_legacy']['status'] == 'not_comparable'
    assert wrong_device['vs_legacy']['status'] == wrong_size['vs_legacy']['status'] == 'unavailable'
