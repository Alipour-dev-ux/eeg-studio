"""Update 16b: the 'How to cite' reader must find an ORCID that is indented under authors in CITATION.cff."""
import unittest

from eeg_studio import citation as C

CFF = """cff-version: 1.2.0
title: "EEG Studio"
version: "1.14.0"
date-released: "2026-12-15"
doi: "10.5281/zenodo.25130056"
authors:
  - given-names: "Mohammad T."
    family-names: "Alipour"
    orcid: "https://orcid.org/0009-0006-0437-2655"
repository-code: "https://example.org/repo"
"""


class CffValue(unittest.TestCase):
    def test_indented_and_top_level_keys(self):
        self.assertEqual(C._cff_value(CFF, "orcid"), "https://orcid.org/0009-0006-0437-2655")
        self.assertEqual(C._cff_value(CFF, "doi"), "10.5281/zenodo.25130056")
        self.assertEqual(C._cff_value(CFF, "date-released"), "2026-12-15")
        self.assertEqual(C._cff_value(CFF, "repository-code"), "https://example.org/repo")
        self.assertEqual(C._cff_value(CFF, "missing"), "")

    def test_doi_does_not_match_inside_other_keys(self):
        self.assertEqual(C._cff_value('identifiers_doi: "x"\n', "doi"), "")


if __name__ == "__main__":
    unittest.main()
