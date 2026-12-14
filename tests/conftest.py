# SPDX-License-Identifier: MPL-2.0
"""Builds hid_host once, before the first test."""
import pytest

import support


@pytest.fixture(scope="session", autouse=True)
def host_program():
    """The host program, built from the one source list."""
    support.build()
