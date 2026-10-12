from beliefnav_api.serve import ServeConfig, cache_key
from beliefnav_core.config import NeedConfig


def test_cache_key_is_stable():
    assert cache_key(ServeConfig(), NeedConfig()) == cache_key(
        ServeConfig(), NeedConfig()
    )


def test_cache_key_changes_with_the_model_or_the_need_config():
    base = cache_key(ServeConfig(), NeedConfig())
    assert cache_key(ServeConfig(revision="other"), NeedConfig()) != base
    assert cache_key(ServeConfig(), NeedConfig(alpha=0.2)) != base


def test_serves_tls_on_8443_by_default():
    cfg = ServeConfig()
    assert cfg.port == 8443 and cfg.vllm_url.startswith("http://127.0.0.1")
