"""ComfyUI nodes for Automatio: run a task, search the web, read a page, take a screenshot."""

from __future__ import annotations

import io
import os
import urllib.request
from pathlib import Path

import numpy as np
import torch
from PIL import Image

from .automatio_client import KEYS_URL, Automatio, AutomatioError, task_text

CATEGORY = "Automatio"
KEY_FILE = Path(__file__).parent / "api_key.txt"
MAX_PICTURE_BYTES = 40_000_000


def _client() -> Automatio:
    # The key is no input on purpose: ComfyUI saves inputs into every workflow and picture.
    key = os.environ.get("AUTOMATIO_API_KEY", "")
    if not key.strip() and KEY_FILE.is_file():
        key = KEY_FILE.read_text(encoding="utf-8")
    if not key.strip():
        raise AutomatioError(
            f"No Automatio API key. Create one at {KEYS_URL}, then set the environment variable "
            f"AUTOMATIO_API_KEY or save the key in {KEY_FILE}, and run again."
        )
    return Automatio(key, source="comfyui")


def _filled(value: str, name: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError(f"{name} is empty.")
    return value


def _stop_if_interrupted(_task: dict) -> None:
    from comfy.model_management import throw_exception_if_processing_interrupted

    throw_exception_if_processing_interrupted()


class AutomatioRunTask:
    DESCRIPTION = "Give a task to an Automatio agent in plain words and get its written answer. It can take minutes and spends credits of your Automatio account."
    CATEGORY = CATEGORY
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "FLOAT")
    RETURN_NAMES = ("answer", "task_id", "credits_spent")
    OUTPUT_TOOLTIPS = ("What the agent wrote.", "Connect it to continue the same conversation.", "Credits the task spent.")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "goal": ("STRING", {"multiline": True, "default": "", "tooltip": "What the agent should do, with every fact it needs."}),
                "max_wait_minutes": ("INT", {"default": 10, "min": 1, "max": 120, "tooltip": "After this time the node stops with an error that names the task id. The task itself goes on."}),
                "run_number": ("INT", {"default": 0, "min": 0, "max": 2**31 - 1, "control_after_generate": False, "tooltip": "ComfyUI keeps an answer until an input changes. Change this number to run the same goal again."}),
            },
            "optional": {
                "previous_task_id": ("STRING", {"default": "", "forceInput": True, "tooltip": "The task_id of an earlier task, to continue its conversation."}),
            },
        }

    def run(self, goal, max_wait_minutes, run_number, previous_task_id=""):
        client = _client()
        job = client.start_task(_filled(goal, "goal"), previous_task_id.strip())
        task = client.wait_for_task(job, max_wait=max_wait_minutes * 60, interval=3, each=_stop_if_interrupted)
        text = task_text(task, job)
        if task.get("status") != "completed":
            raise AutomatioError(text)
        return (text, job, float(task.get("creditsSpent") or 0))


class AutomatioSearch:
    DESCRIPTION = "Search the web with Automatio."
    CATEGORY = CATEGORY
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("results", "first_url")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "query": ("STRING", {"multiline": False, "default": ""}),
                "max_results": ("INT", {"default": 5, "min": 1, "max": 10}),
            },
            "optional": {
                "country": ("STRING", {"default": "", "tooltip": "Two letters, for example de. Empty for a general search."}),
                "language": ("STRING", {"default": "", "tooltip": "Two letters, for example en."}),
            },
        }

    def run(self, query, max_results, country="", language=""):
        found = _client().search(_filled(query, "query"), country.strip(), language.strip())[:max_results]
        text = "\n\n".join(f"{r.get('title') or ''}\n{r.get('url') or ''}\n{r.get('description') or ''}".strip() for r in found)
        return (text or "No results.", str(found[0].get("url") or "") if found else "")


class AutomatioReadPage:
    DESCRIPTION = "Read a web page as Markdown text with Automatio."
    CATEGORY = CATEGORY
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("text", "title")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "url": ("STRING", {"default": "https://example.com"}),
                "max_characters": ("INT", {"default": 20000, "min": 100, "max": 1000000, "tooltip": "Longer pages are cut here."}),
            }
        }

    def run(self, url, max_characters):
        page = _client().read_page(_filled(url, "url"))
        return (str(page.get("content") or "")[:max_characters], str(page.get("title") or ""))


class AutomatioScreenshot:
    DESCRIPTION = "Take a picture of a web page with Automatio, as an image for the rest of your workflow."
    CATEGORY = CATEGORY
    FUNCTION = "run"
    RETURN_TYPES = ("IMAGE", "STRING")
    RETURN_NAMES = ("image", "title")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "url": ("STRING", {"default": "https://example.com"}),
                "device": (["desktop", "tablet", "mobile"],),
                "full_page": ("BOOLEAN", {"default": False}),
            }
        }

    def run(self, url, device, full_page):
        shot = _client().screenshot(_filled(url, "url"), device, full_page)
        link = str(shot.get("screenshotUrl") or "")
        if not link.startswith("https://"):
            raise AutomatioError("Automatio returned no picture.")
        with urllib.request.urlopen(link, timeout=60) as response:
            raw = response.read(MAX_PICTURE_BYTES + 1)
        if len(raw) > MAX_PICTURE_BYTES:
            raise AutomatioError("The picture is too large.")
        pixels = np.asarray(Image.open(io.BytesIO(raw)).convert("RGB"), dtype=np.float32) / 255.0
        return (torch.from_numpy(pixels.copy())[None,], str(shot.get("title") or ""))


NODE_CLASS_MAPPINGS = {
    "AutomatioRunTask": AutomatioRunTask,
    "AutomatioSearch": AutomatioSearch,
    "AutomatioReadPage": AutomatioReadPage,
    "AutomatioScreenshot": AutomatioScreenshot,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "AutomatioRunTask": "Automatio: Run Task",
    "AutomatioSearch": "Automatio: Search the Web",
    "AutomatioReadPage": "Automatio: Read Page",
    "AutomatioScreenshot": "Automatio: Screenshot",
}
