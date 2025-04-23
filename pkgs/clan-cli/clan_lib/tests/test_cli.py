import pytest
from clan_lib.tests.helpers import cli
from clan_lib.tests.stdout import CaptureOutput


def test_help(capture_output: CaptureOutput) -> None:
    with capture_output as output, pytest.raises(SystemExit):
        cli.run(["--help"])
    assert output.out.startswith("usage:")
