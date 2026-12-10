#!/usr/bin/env python3
import json
import subprocess
import sys
from os import environ
from pathlib import Path

TITLE_MODEL = "haiku"
TARGET_TITLE_LENGTH = 10
MAX_TITLE_LENGTH = 30
TITLE_INSTRUCTION = (
    "ユーザーが AI エージェントに依頼した作業内容が入力されます。"
    f"その作業を表す{TARGET_TITLE_LENGTH}文字以内の日本語タイトルを1つだけ出力してください。"
    "固有名詞以外の英単語は使わず、説明・引用符・句読点は付けないでください。"
)
QUOTE_CHARS = "\"'`「」『』"
RENAME_FLAG = "--rename"


def is_untitled_worktree(workspace):
    worktree = workspace.get("worktree")
    if not worktree or not worktree.get("is_linked_worktree"):
        return False
    return workspace.get("label") == Path(worktree["checkout_path"]).name


def main(env, payload, query, spawn):
    workspace_id = env.get("HERDR_WORKSPACE_ID")
    herdr = env.get("HERDR_BIN_PATH")
    prompt = payload.get("prompt", "").strip()
    if not workspace_id or not herdr or not prompt:
        return

    response = json.loads(query([herdr, "workspace", "get", workspace_id]))
    if is_untitled_worktree(response["result"]["workspace"]):
        spawn(prompt)


def clean_title(output):
    lines = [line.strip().strip(QUOTE_CHARS).strip() for line in output.splitlines()]
    title = next((line for line in lines if line), "")
    return title[:MAX_TITLE_LENGTH]


def without_herdr(env):
    return {key: value for key, value in env.items() if not key.startswith("HERDR_")}


def rename_with_title(env, prompt, generate, run):
    command = [
        "claude",
        "-p",
        "--model",
        TITLE_MODEL,
        "--system-prompt",
        TITLE_INSTRUCTION,
        "--tools",
        "",
        "--strict-mcp-config",
        "--disable-slash-commands",
        "--no-session-persistence",
    ]
    title = clean_title(generate(command, prompt, without_herdr(env)))
    if title:
        run([env["HERDR_BIN_PATH"], "workspace", "rename", env["HERDR_WORKSPACE_ID"], title])


def query_output(command):
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


def spawn_detached(prompt):
    child = subprocess.Popen(
        [sys.executable, __file__, RENAME_FLAG],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        text=True,
    )
    child.stdin.write(prompt)
    child.stdin.close()


def generate_output(command, prompt, env):
    return subprocess.run(
        command, input=prompt, env=env, check=True, capture_output=True, text=True
    ).stdout


def run_checked(command):
    subprocess.run(command, check=True, stdout=subprocess.DEVNULL)


if __name__ == "__main__":
    try:
        if sys.argv[1:] == [RENAME_FLAG]:
            rename_with_title(environ, sys.stdin.read(), generate_output, run_checked)
        else:
            main(environ, json.load(sys.stdin), query_output, spawn_detached)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError):
        pass
