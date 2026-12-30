# Automatio for ComfyUI

Four nodes that bring the web into a workflow, through [Automatio](https://automatio.ai).

| Node | In | Out |
|---|---|---|
| Automatio: Run Task | a goal in plain words | the agent's answer, the task id, credits spent |
| Automatio: Search the Web | a query | titles, addresses and short texts, the first address |
| Automatio: Read Page | an address | the page as Markdown, its title |
| Automatio: Screenshot | an address, a device | the page as an `IMAGE`, its title |

Two examples:

- **A prompt from research.** Run Task with "Find out what a 1930s Tallinn tram looked like. Answer with one image prompt of at most 60 words." Connect `answer` to the text of your CLIP Text Encode node.
- **A web page as a picture.** Screenshot, then Preview Image, or any node that takes an image.

A ready workflow is in `example_workflows/`.

## Install

Search for "Automatio" in ComfyUI Manager, or:

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/automatio-co/comfyui-automatio
```

No extra Python packages are needed.

## API key

1. Create a key at [automatio.ai/integrations](https://automatio.ai/integrations?tab=api-keys). For Run Task, allow agent runs for the key.
2. Set the environment variable `AUTOMATIO_API_KEY` before you start ComfyUI, or save the key as `api_key.txt` in this folder.

The key is not an input of the nodes, because ComfyUI saves inputs into every workflow and every picture it makes.

## Good to know

- Calls spend credits of your Automatio account. An account is free to start, with 1,000 credits. A search or a page costs 1 credit, a screenshot 2; a task costs what the agent uses. See [prices](https://automatio.ai/pricing).
- ComfyUI keeps an answer until an input changes. Raise `run_number` to run the same goal again.
- A task can take minutes. Interrupt stops the waiting, not the task.
- Goals, queries and addresses go to automatio.ai. See the [privacy policy](https://automatio.ai/privacy).

Questions: support@automatio.ai. License: MIT.
