from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest

from app.tools.arxiv_tool import search_arxiv


def _fake_result(title="A Paper", authors=("Alice", "Bob")):
    r = MagicMock()
    r.title = title
    r.authors = [MagicMock(name=a) for a in authors]
    for mock_author, name in zip(r.authors, authors):
        mock_author.name = name
    r.published = datetime(2024, 1, 1)
    r.summary = "This paper is about something interesting.\nSecond line."
    r.pdf_url = "https://arxiv.org/pdf/1234.5678"
    r.get_short_id.return_value = "1234.5678"
    return r


def test_search_arxiv_rejects_empty_query():
    with pytest.raises(ValueError):
        search_arxiv("", num_papers=3)


def test_search_arxiv_rejects_whitespace_query():
    with pytest.raises(ValueError):
        search_arxiv("   ", num_papers=3)


@patch("app.tools.arxiv_tool.arxiv.Client")
def test_search_arxiv_returns_parsed_papers(mock_client_cls):
    mock_client = MagicMock()
    mock_client.results.return_value = [_fake_result()]
    mock_client_cls.return_value = mock_client

    papers = search_arxiv("large language models", num_papers=1)

    assert len(papers) == 1
    paper = papers[0]
    assert paper["title"] == "A Paper"
    assert paper["authors"] == ["Alice", "Bob"]
    assert paper["published"] == "2024-01-01"
    assert "Second line" in paper["summary"]
    assert paper["arxiv_id"] == "1234.5678"


@patch("app.tools.arxiv_tool.arxiv.Client")
def test_search_arxiv_clamps_num_papers_to_max(mock_client_cls, monkeypatch):
    from app import config

    monkeypatch.setattr(config.settings, "max_papers", 2)

    mock_client = MagicMock()
    mock_client.results.return_value = [_fake_result(), _fake_result()]
    mock_client_cls.return_value = mock_client

    search_arxiv("topic", num_papers=50)

    # arxiv.Search should have been constructed with max_results clamped to 2
    called_args, called_kwargs = mock_client.results.call_args_list, None
    # Instead, verify via the Search object passed into client.results
    search_obj = mock_client.results.call_args[0][0]
    assert search_obj.max_results == 2
