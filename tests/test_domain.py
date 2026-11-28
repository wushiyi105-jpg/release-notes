import json

import pytest

from release_notes.domain.reconcile import DomainError, run
from release_notes.iface.config import PRODUCT


def test_sample_runs_and_keeps_business_expectation():
    result = run(PRODUCT["sample"])
    assert result["sections"]
    assert result["artifact"]["content"]
    assert '3 条兼容提醒' in json.dumps(result, ensure_ascii=False)


def test_empty_input_is_explained():
    with pytest.raises(DomainError, match="为空"):
        run({"{first}": ""})
