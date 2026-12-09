"""RepX is terminal to the actual host, not merely its current world lease."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from unienv_sim.assets import _parity_runner as runner


@pytest.mark.parametrize('needs_surrogate', [True, False])
def test_repx_supervisor_uses_fresh_host_and_preserves_original_report(tmp_path, monkeypatch, needs_surrogate):
    from unienv_sim import plugins
    from unienv_sim.remote import launch

    events = []
    live = set()

    class Host:
        def __init__(self, spec, config, *, kill_on_owner_exit, disposable_asset_audit):
            assert kill_on_owner_exit and not live
            self.address = f'host-{len(events)}'
            live.add(self.address)
            events.append(('open', self.address, disposable_asset_audit))

        def close(self):
            live.remove(self.address)
            events.append(('close', self.address))

    monkeypatch.setattr(plugins, 'get_backend', lambda name: SimpleNamespace(name=name))
    monkeypatch.setattr(launch, 'Session', Host)

    def worker(command, log, timeout):
        cfg = json.loads(Path(command[-2]).read_text())
        address = cfg['address']
        assert live == {address}
        assert 0 < timeout <= 60
        events.append(('worker', address, cfg['surrogate_only']))
        if cfg['surrogate_only']:
            assert not cfg['disposable'] and not cfg.get('defer_surrogate')
            report = {'status': 'passed', 'items': [], 'checks': {'actuator_response': {'passed': 1}}}
        else:
            assert cfg['disposable'] and cfg['defer_surrogate']
            report = {'status': 'incomplete', 'items': [{'status': 'unavailable', 'cause': 'coverage'}],
                      'checks': {'actuator_response': {'unavailable': 1}}, '_request_surrogate': needs_surrogate}
        Path(command[-1]).write_text(json.dumps({**report, 'backend': cfg['backend'], 'source': cfg['path']}))

    monkeypatch.setattr(runner, '_run_process', worker)
    report = runner._run_asset(tmp_path, {'path': 'original.xml', 'backend': 'isaaclab', 'timeout': 60}, 'kit')
    stages = [('open', 'host-0', True), ('worker', 'host-0', False), ('close', 'host-0')]
    if needs_surrogate:
        stages += [('open', 'host-3', False), ('worker', 'host-3', True), ('close', 'host-3')]
        assert report['evidence']['actuator_surrogate']['status'] == 'passed'
        assert report['evidence']['actuator_surrogate']['evidence_only']
    assert events == stages and not live
    assert '_request_surrogate' not in report
    assert report['status'] == 'incomplete' and report['checks']['actuator_response'] == {'unavailable': 1}
