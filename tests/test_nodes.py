"""Run inside a ComfyUI checkout: COMFYUI_PATH=/path/to/ComfyUI pytest tests"""

import importlib.util
import io
import json
import os
import sys
import urllib.error
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if os.environ.get("COMFYUI_PATH"):
    sys.path.insert(0, os.environ["COMFYUI_PATH"])

spec = importlib.util.spec_from_file_location("automatio_pack", ROOT / "__init__.py", submodule_search_locations=[str(ROOT)])
pack = importlib.util.module_from_spec(spec)
sys.modules["automatio_pack"] = pack
spec.loader.exec_module(pack)
from automatio_pack import automatio_client as api, nodes  # noqa: E402


class Answer(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


@pytest.fixture
def server(monkeypatch):
    """Answers in order: a dict is a 200, a tuple is (status, body). Keeps what was sent."""
    sent, answers = [], []

    def open_(request, timeout):
        sent.append((request.method, request.full_url, json.loads(request.data or b"null"), dict(request.header_items())))
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, tuple):
            raise urllib.error.HTTPError(request.full_url, answer[0], "", {}, io.BytesIO(json.dumps(answer[1]).encode()))
        return Answer(json.dumps(answer).encode())

    monkeypatch.setattr(api._opener, "open", open_)
    monkeypatch.setattr(api.time, "sleep", lambda _s: None)
    monkeypatch.setenv("AUTOMATIO_API_KEY", "test-key")
    monkeypatch.setattr(nodes, "_stop_if_interrupted", lambda _t: None)
    return sent, answers


def test_every_node_is_complete():
    assert set(pack.NODE_CLASS_MAPPINGS) == set(pack.NODE_DISPLAY_NAME_MAPPINGS)
    for cls in pack.NODE_CLASS_MAPPINGS.values():
        assert len(cls.RETURN_TYPES) == len(cls.RETURN_NAMES)
        assert callable(getattr(cls(), cls.FUNCTION))
        names = {n for group in cls.INPUT_TYPES().values() for n in group}
        assert not any("key" in n for n in names)


def test_task_waits_for_the_answer(server):
    sent, answers = server
    answers += [{"jobId": "j1", "status": "running"}, {"status": "running"}, {"status": "completed", "result": "Hello", "creditsSpent": 7}]
    assert nodes.AutomatioRunTask().run("Say hello", 1, 0) == ("Hello", "j1", 7.0)
    assert sent[0][2]["goal"] == "Say hello" and sent[0][2]["idempotencyKey"].startswith("comfyui-")
    assert sent[0][3]["Authorization"] == "Bearer test-key"


def test_a_lost_start_is_repeated_with_the_same_key(server):
    sent, answers = server
    answers += [OSError(), {"jobId": "j1"}, {"status": "completed", "result": "ok"}]
    nodes.AutomatioRunTask().run("Go", 1, 0, "earlier")
    assert sent[0][2] == sent[1][2] and sent[0][2]["conversationId"] == "earlier"


@pytest.mark.parametrize("status", ["failed", "cancelled", "awaiting_input", "running"])
def test_a_task_without_answer_is_an_error(server, monkeypatch, status):
    _, answers = server
    answers += [{"jobId": "j1"}, {"status": status}]
    monkeypatch.setattr(api.time, "monotonic", iter([0.0, 1e9]).__next__)
    with pytest.raises(api.AutomatioError):
        nodes.AutomatioRunTask().run("Go", 1, 0)


def test_a_paid_call_is_not_repeated_after_a_failure(server):
    sent, answers = server
    answers += [(500, {"error": "Broken."})]
    with pytest.raises(api.AutomatioError, match="Broken"):
        nodes.AutomatioSearch().run("tea", 5)
    assert len(sent) == 1


def test_a_refusal_shows_its_remedy(server):
    _, answers = server
    answers += [(402, {"error": "No credits.", "remedy": {"action": "Add credits.", "url": "https://automatio.ai/pricing"}})]
    with pytest.raises(api.AutomatioError, match=r"402.*No credits\. Add credits\. https://automatio\.ai/pricing"):
        nodes.AutomatioReadPage().run("https://example.com", 100)


def test_no_key_says_where_to_get_one(monkeypatch, tmp_path):
    monkeypatch.delenv("AUTOMATIO_API_KEY", raising=False)
    monkeypatch.setattr(nodes, "KEY_FILE", tmp_path / "api_key.txt")
    with pytest.raises(api.AutomatioError, match="api-keys"):
        nodes.AutomatioSearch().run("tea", 5)
    (tmp_path / "api_key.txt").write_text(" from-file \n")
    assert nodes._client()._key == "from-file"


def test_search_and_page(server):
    sent, answers = server
    answers += [
        {"success": True, "data": {"results": [{"title": "A", "url": "https://a.example", "description": "x"}, {"title": "B", "url": "https://b.example"}]}},
        {"success": True, "data": {"content": "0123456789", "title": "T"}},
        {"success": True, "data": {"results": []}},
    ]
    assert nodes.AutomatioSearch().run("tea", 1, "DE") == ("A\nhttps://a.example\nx", "https://a.example")
    assert sent[0][2] == {"query": "tea", "country": "de"}
    assert nodes.AutomatioReadPage().run("https://a.example", 4) == ("0123", "T")
    assert nodes.AutomatioSearch().run("nothing", 1) == ("No results.", "")


def test_screenshot_is_a_comfy_image(server, monkeypatch):
    from PIL import Image

    _, answers = server
    answers += [{"success": True, "data": {"screenshotUrl": "https://pictures.example/x.png", "title": "T"}}]
    raw = io.BytesIO()
    Image.new("RGB", (4, 3), (255, 0, 0)).save(raw, "PNG")
    monkeypatch.setattr(nodes.urllib.request, "urlopen", lambda *_a, **_k: Answer(raw.getvalue()))
    image, title = nodes.AutomatioScreenshot().run("https://a.example", "desktop", False)
    assert tuple(image.shape) == (1, 3, 4, 3) and float(image[0, 0, 0, 0]) == 1.0 and title == "T"
