"""Owner: M2. Language-understanding tests."""
from src.nlu import parse
from src.schemas import INTENTS, REQUIRED_SLOTS


def test_parse_returns_contract_shape():
    out = parse("CE-03 shoreline 42.7 m at 10:40 today", {})
    assert out["intent"] in INTENTS
    assert all(slot in out for slot in REQUIRED_SLOTS)
    assert isinstance(out["missing"], list)


# TODO(M2): ~30 messy sentences with expected fields (feeds the extraction-accuracy metric),
#           cm -> m conversion, ambiguous / gibberish input.
