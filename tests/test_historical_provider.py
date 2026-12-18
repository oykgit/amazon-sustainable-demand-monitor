from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from historical_provider import preview_keepa
from provider_readiness import readiness

ROOT = Path(__file__).resolve().parents[1]
CONFIGURED = {
    'KEEPA_API_KEY': 'synthetic-key',
    'RESEARCH_PROVIDER_NETWORK_ENABLED': 'true',
    'RESEARCH_PROVIDER_MAX_DAILY_REQUESTS': '10000',
}


@pytest.mark.parametrize('environment', [{}, CONFIGURED, {
    'KEEPA_API_KEY': 'synthetic-key',
    'RESEARCH_PROVIDER_NETWORK_ENABLED': 'true',
    'RESEARCH_PROVIDER_MAX_DAILY_REQUESTS': 'invalid',
}])
def test_legacy_preview_is_unconditionally_disabled(environment):
    opener = Mock(side_effect=AssertionError('Network must not be used'))
    with patch('urllib.request.urlopen', side_effect=AssertionError('Network must not be used')) as network:
        for _ in range(3):
            result = preview_keepa('B008S8RJKK', environ=environment, opener=opener)
            assert result['status'] == 'LIVE_DISABLED'
            assert result['network_requests'] == result['database_writes'] == 0
            assert result['purchases_enabled'] is False
            assert result['historical_demand_verified'] is False
            assert 'synthetic-key' not in str(result)
        network.assert_not_called()
    opener.assert_not_called()


def test_process_environment_cannot_reactivate_preview(monkeypatch):
    for key, value in CONFIGURED.items():
        monkeypatch.setenv(key, value)
    assert preview_keepa('B008S8RJKK')['status'] == 'LIVE_DISABLED'


def test_bad_asin():
    assert preview_keepa('invalid!', environ=CONFIGURED)['status'] == 'INVALID_ASIN'


def test_unsupported_market():
    assert preview_keepa('B008S8RJKK', market='IE', environ=CONFIGURED)['status'] == 'UNSUPPORTED_MARKET'


def test_dashboard_has_no_legacy_preview_call():
    import ast
    tree = ast.parse((ROOT / 'app.py').read_text(encoding='utf-8'))
    assert not any(isinstance(n, ast.ImportFrom) and n.module == 'historical_provider' for n in ast.walk(tree))
    assert not any(isinstance(n, ast.Name) and n.id == 'preview_keepa' for n in ast.walk(tree))
    assert not any(isinstance(n, ast.Constant) and n.value == 'v123_keepa' for n in ast.walk(tree))


def test_configured_provider_is_not_authorized():
    report = readiness('Keepa', CONFIGURED)
    assert report['network_requested_by_configuration'] is True
    assert report['live_collection_authorized'] is False
    assert report['configured_budget_enforced'] is False
    assert report['network_requests'] == 0


def test_ebay_scope_remains_offline():
    from phase3c_browse import demo
    result = demo()
    assert result['mode'] == 'SYNTHETIC_OFFLINE_ONLY'
    assert result['browse_requests'] == 0
    assert result['browse_collection_authorized'] is False
    assert result['post_activation_authorized'] is False
