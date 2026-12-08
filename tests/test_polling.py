"""Fixed polling values."""

from custom_components.lametric_local_extended.polling import POLLING, Polling


def test_polling_values_are_fixed() -> None:
    """The values of the polling experiment, no files involved."""
    polling = Polling()
    assert polling.get("main_interval") == 12
    assert polling.get("tolerate_failures") == 2
    assert set(POLLING) >= {"settings_interval", "request_gap", "retries"}
