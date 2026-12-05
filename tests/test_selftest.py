from mtl.cli import main


def test_selftest_passes():
    assert main(["selftest"]) == 0
