# AI analyst

Explains one alert in plain language, and shows the evidence behind every sentence. It is **off** until you turn it on.
It reads only. It cannot change an alert, a device or anything else.

## Turn it on, free and on your own computer

1. Install [Ollama](https://ollama.com/download).
2. Download a model once: `ollama pull qwen2.5:3b` (about 2 GB).
3. Start BreachGrid with one extra setting:

   - **Windows:** `set BREACHGRID_AI_PROVIDER=ollama`, then `"Start BreachGrid.bat"` in the same window
   - **Linux and macOS:** `BREACHGRID_AI_PROVIDER=ollama uv run breachgrid serve`

Nothing leaves your computer. An answer takes from a few seconds to a minute, depending on the computer.

## Or use a hosted model

| Setting | Value |
|---|---|
| `BREACHGRID_AI_PROVIDER` | `anthropic` |
| `BREACHGRID_AI_API_KEY` | Your key. It costs money to use |
| `BREACHGRID_AI_MODEL` | Optional, to choose another model |

The details of an alert then leave your building. The panel shows where they go before you press the button. The hosted
connection is tested against a stand-in server, and has not been used with a real key yet.

## What the model receives

The alert's title, severity, device, room, times, technique and evidence, and up to ten other active alerts. Names and email
addresses of BreachGrid users are never added. **What the model was given** in the panel lists everything that was sent.

## Why it can be trusted, and where it cannot

Attackers can write text that ends up in an alert, so neither the alert nor the model is trusted:

1. Text that looks like instructions to an AI is withheld from the model, and the analyst is told.
2. The model has no tools. The worst it can do is write a wrong sentence.
3. A sentence is removed unless it names a fact that exists. It is also removed if it contains a link, an address that is in no
   fact, or a verdict such as "harmless" or "false positive".

These checks cannot tell whether a sentence is a **correct reading** of its evidence. Always look at the evidence.

## Evaluation

`tools/evaluate_assistant.py` asks a real model about ordinary and hostile alerts, and fails if a misleading sentence would be
shown. CI runs it with a free model whenever the assistant changes.
