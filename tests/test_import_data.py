import sys
from pathlib import Path
from typing import Dict

import pytest

sys.path.append(str(Path(__file__).parent.parent))

from scripts.import_data import (
    create_embedding_text,
    extract_doi,
    extract_institution,
    extract_orcid,
    parse_author,
    parse_publication,
    reconstruct_abstract,
)


@pytest.fixture
def sample_inverted_index() -> Dict:
    return {"This": [0], "is": [1], "a": [2], "test": [3]}


@pytest.fixture
def sample_authorship() -> Dict:
    return {
        "author": {"display_name": "John Doe", "orcid": "https://orcid.org/0000-0001-2345-6789"},
        "institutions": [{"display_name": "University of Tartu"}],
    }


@pytest.fixture
def sample_work() -> Dict:
    return {
        "doi": "https://doi.org/10.1234/example",
        "title": "Test Publication",
        "publication_year": 2024,
        "abstract_inverted_index": {"Test": [0], "abstract": [1]},
        "authorships": [{"author": {"display_name": "John Doe"}, "institutions": []}],
    }


@pytest.fixture
def sample_publication() -> Dict:
    return {
        "doi": "10.1234/1",
        "title": "Test Title",
        "abstract": "Test abstract",
        "publication_year": 2024,
        "authors": [{"name": "Author 1", "orcid": None, "institution": None}],
    }


class TestAbstractReconstruction:
    def test_reconstruct_with_valid_index(self, sample_inverted_index):
        result = reconstruct_abstract(sample_inverted_index)
        assert result == "This is a test"

    def test_reconstruct_with_empty_index(self):
        assert reconstruct_abstract({}) == ""
        assert reconstruct_abstract(None) == ""

    def test_reconstruct_with_multiple_word_positions(self):
        inverted_index = {"word": [0, 3], "another": [1], "test": [2]}
        result = reconstruct_abstract(inverted_index)
        assert result == "word another test word"

    @pytest.mark.parametrize(
        "input_index,expected",
        [
            ({}, ""),
            (None, ""),
            ({"single": [0]}, "single"),
            ({"a": [1], "b": [0]}, "b a"),
        ],
    )
    def test_reconstruct_various_inputs(self, input_index, expected):
        assert reconstruct_abstract(input_index) == expected


class TestFieldExtraction:
    @pytest.mark.parametrize(
        "input_orcid,expected",
        [
            ("https://orcid.org/0000-0001-2345-6789", "0000-0001-2345-6789"),
            ("0000-0001-2345-6789", "0000-0001-2345-6789"),
            (None, None),
            ("", None),
        ],
    )
    def test_extract_orcid(self, input_orcid, expected):
        assert extract_orcid(input_orcid) == expected

    @pytest.mark.parametrize(
        "input_doi,expected",
        [
            ("https://doi.org/10.1234/example", "10.1234/example"),
            ("10.1234/example", "10.1234/example"),
            (None, None),
            ("", None),
        ],
    )
    def test_extract_doi(self, input_doi, expected):
        assert extract_doi(input_doi) == expected

    def test_extract_institution_with_valid_data(self):
        institutions = [{"display_name": "University of Tartu"}]
        assert extract_institution(institutions) == "University of Tartu"

    def test_extract_institution_with_invalid_data(self):
        assert extract_institution([]) is None
        assert extract_institution(None) is None
        assert extract_institution([{"name": "Invalid"}]) is None


class TestPublicationParsing:
    def test_parse_author_with_complete_data(self, sample_authorship):
        result = parse_author(sample_authorship)
        assert result["name"] == "John Doe"
        assert result["orcid"] == "0000-0001-2345-6789"
        assert result["institution"] == "University of Tartu"

    def test_parse_author_with_missing_data(self):
        result = parse_author({})
        assert result["name"] == ""
        assert result["orcid"] is None
        assert result["institution"] is None

    def test_parse_publication_with_valid_data(self, sample_work):
        result = parse_publication(sample_work)
        assert result is not None
        assert result["doi"] == "10.1234/example"
        assert result["title"] == "Test Publication"
        assert result["abstract"] == "Test abstract"
        assert result["publication_year"] == 2024
        assert len(result["authors"]) == 1

    @pytest.mark.parametrize("missing_field", ["doi", "title"])
    def test_parse_publication_with_missing_required_fields(self, sample_work, missing_field):
        if missing_field == "doi":
            del sample_work["doi"]
        elif missing_field == "title":
            sample_work["title"] = ""
        assert parse_publication(sample_work) is None

    def test_create_embedding_text(self, sample_publication):
        result = create_embedding_text(sample_publication)
        assert result == "Test Title. Test abstract"

    def test_create_embedding_text_without_abstract(self, sample_publication):
        del sample_publication["abstract"]
        result = create_embedding_text(sample_publication)
        assert result == "Test Title"
