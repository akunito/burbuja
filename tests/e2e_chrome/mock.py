"""tests/e2e/engines_mock.py in replay mode; new recordings are made with the Zen run."""
from tests.e2e.engines_mock import Mock


class ChromeMock(Mock):
    def __init__(self):
        super().__init__('replay')
