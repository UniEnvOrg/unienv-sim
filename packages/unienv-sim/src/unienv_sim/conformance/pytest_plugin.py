"""pytest plugin registering the conformance kit options (``--backend``, ``--report``)."""


def pytest_addoption(parser):
    group = parser.getgroup("unienv-sim conformance")
    group.addoption("--backend", action="store", default=None, help="backend to check")
    group.addoption("--report", action="store", default=None, help="write the JSON conformance report here")
