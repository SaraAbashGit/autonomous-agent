# Autonomous Agent with Code Execution Tool

A "Claude Code"-style agent built on the OpenAI Responses API.
The agent receives a request in natural language, thinks, writes Python code and runs it
on the local machine — **only after the user approves**.

## Features
- **Code execution tool** (`exec_code`) — runs Python code in a separate process, with a 30-second timeout.
- **Visible reasoning** — the model's reasoning summary is printed at every step.
- **Conversation log** — the agent remembers the whole conversation, including tool results.
- **Human in the loop** — before every run the code is shown, and the user approves (`y`) or rejects (`n`).
- **Limits** — up to 10 steps per question, plus token limits per response and per conversation.
- **Standalone exe** — can be packaged into a single executable with PyInstaller.

## Files
| File | Description |
|---|---|
| `claude.py` | The main agent (code execution) |
| `main.py` | Log-analysis agent (earlier exercise) |
| `logs/` | Sample log files for `main.py` |
| `.env.example` | Example settings file |
| `requirements.txt` | Required packages |

## Setup
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Create a `.env` file based on `.env.example`:
```
OPENAI_API_KEY=sk-...
MODEL=gpt-5.4-mini
```
> A model that supports reasoning is required (e.g. `gpt-5.4-mini`).

## Usage
```powershell
python claude.py
```
Example:
```
>>> User: How many files are in the current folder?
>>> Tool use: exec_code
>>>Tool Approve :y/n
 import os
 ...
 y
>>> Tool result: 11
[step 1/10 | tokens 846]
>>> Assistant: There are 11 files in the current folder.
```
Type `q` to exit.

## Building an exe
```powershell
pip install pyinstaller
pyinstaller --onefile --name MyAgent claude.py
```
The file is created at `dist\MyAgent.exe`. To run it, place a `.env` file next to it.
The exe does not require Python to be installed — it runs the model's code through its `--run-code` mode.

## ⚠️ Security
- The agent runs real code on your machine. Always read the code before approving.
- Never upload or share your `.env` file — it contains your API key.
- Distributing the exe to others is not recommended.
