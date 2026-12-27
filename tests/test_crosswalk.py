"""ADR-0013: the crosswalk file and the security catalogue agree."""
import re

import yaml

from tests.conftest import ROOT


def test_every_catalogue_test_is_in_the_crosswalk():
    cat = (ROOT / "docs" / "security-test-catalogue.md").read_text()
    ids = set(re.findall(r"^\| (S[AB]-\d\d) \|", cat, flags=re.M))
    xw = yaml.safe_load((ROOT / "standards" / "crosswalk.yaml").read_text())["tests"]
    assert ids == set(xw), f"only in catalogue: {ids - set(xw)}; only in crosswalk: {set(xw) - ids}"
    for tid, e in xw.items():
        assert e["owasp_mcp_top10"] or e["owasp_agentic_top10"] or e["owasp_llm_top10"], tid
