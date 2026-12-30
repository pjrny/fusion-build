from unittest import mock

from fusion_build import hub_client


def test_urllib_transport_sends_explicit_user_agent():
    captured = {}

    class _Resp:
        status = 200

        def read(self):
            return b'{"ok": true}'

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=30):
        captured["ua"] = req.get_header("User-agent")
        return _Resp()

    with mock.patch.object(hub_client.urllib.request, "urlopen", fake_urlopen):
        resp = hub_client.urllib_transport("GET", "https://example.invalid/x", {"Authorization": "Bearer a.b"}, None)
    assert resp.status == 200
    assert captured["ua"].startswith("fusion-build-hub-client/")
    assert "Python-urllib" not in captured["ua"]
