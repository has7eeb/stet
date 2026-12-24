"""The sealed results of Phase 3 were made once. Nobody may change them, not even to correct them."""

from hashlib import sha256
from pathlib import Path

RESULTS = Path(__file__).parent.parent / "docs" / "results"
SEALED = {
    "phase-3-sealed-answers-org.json": "ebf43d87dee455587b172d94eac46460ae50efbe44a0f450b5705e9954526340",
    "phase-3-sealed-answers.json": "47aa59d915393f443b2e7c2aa458bed4a0651a61293f78e4b2f791c59bcbbf3a",
    "phase-3-sealed-claims.json": "0dd14d23e330cd6391264e9bdbf06be4a662971d1f7e206184af29b71899017b",
    "phase-3-sealed-dates-org.json": "6c9c2e1fd0102446cebc853d972aaa4ca9273f509346b14d71c88c7af3aff62e",
    "phase-3-sealed-dates.json": "e287e47eb6a3016c4a987363ab187775e7053189d52d8b55516d0072113ff698",
    "phase-3-sealed-findings-org.json": "a9fc2213b81889d15b899eb0a7fd9a8187f472d44f0be6c489589d12e8a7e35a",
    "phase-3-sealed-marks-org.json": "d5a5a6cea2ab1e50cb089eec3caad21972326da9200a801f4e1562be39ab6014",
    "phase-3-sealed-marks.json": "625967e8cd0eccc34850bb1b0b31cdf969157d2aac42a1820e40a8c1223dd0f5",
    "phase-3-sealed-search-org.json": "cf7ee51abccdf01046d6f5a7abc27bdedebc0752857c87941ec44aac76b52dcf",
    "phase-3-sealed-search.json": "ecee656471581cb1967ad73b3715765e29f116ea12ea9bca783584a0d702f1cc",
}


def test_the_sealed_results_of_phase_3_are_the_first_ones():
    found = {
        f.name: sha256(f.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        for f in RESULTS.glob("phase-3-sealed-*.json")
    }
    assert found == SEALED
