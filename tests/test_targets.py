from urllib.parse import urlparse

from cookbook.ingest.targets import APPROVED_HOSTS, TARGET_RECIPES

EXPECTED_NAMES = [
    "Rice", "Tur Dal Fry", "Paneer Paratha", "Aloo Sabji", "Bhindi Sabji",
    "Gajar Halwa", "Shankarpali", "Aloo Paratha", "Dal Tadka", "Jeera Rice",
]


def test_targets_has_ten_unique_https_urls_from_approved_sites():
    assert [t.name for t in TARGET_RECIPES] == EXPECTED_NAMES
    urls = [t.url for t in TARGET_RECIPES]
    assert len(set(urls)) == 10
    for url in urls:
        parsed = urlparse(url)
        assert parsed.scheme == "https"
        assert parsed.netloc in APPROVED_HOSTS
