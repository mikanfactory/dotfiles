import importlib.util
import json
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
HOOK_PATH = REPO_ROOT / "home/dot_claude/hooks/herdr-workspace-title.py"

spec = importlib.util.spec_from_file_location("herdr_workspace_title", HOOK_PATH)
hook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hook)

HERDR_BIN = "/opt/bin/herdr"
WORKSPACE_ID = "w35"
CHECKOUT_PATH = "/Users/me/yakumo/datahub/worktree-rapid-river-7cc6"


def build_env(**overrides):
    env = {
        "HERDR_BIN_PATH": HERDR_BIN,
        "HERDR_WORKSPACE_ID": WORKSPACE_ID,
        "HERDR_PANE_ID": f"{WORKSPACE_ID}:p1",
        "HERDR_ENV": "1",
        "PATH": "/usr/bin",
    }
    env.update(overrides)
    return env


def workspace_json(label="worktree-rapid-river-7cc6", is_linked_worktree=True):
    workspace = {"workspace_id": WORKSPACE_ID, "label": label}
    workspace["worktree"] = {
        "checkout_path": CHECKOUT_PATH,
        "is_linked_worktree": is_linked_worktree,
    }
    return json.dumps({"result": {"type": "workspace_info", "workspace": workspace}})


class MainTest(unittest.TestCase):
    def setUp(self):
        self.queries = []
        self.spawned = []
        self.workspace = workspace_json()

    def query(self, command):
        self.queries.append(command)
        return self.workspace

    def run_hook(self, env, prompt="ログイン画面のバグを直したい"):
        hook.main(env, {"prompt": prompt}, self.query, self.spawned.append)

    def test_spawns_titling_for_untitled_linked_worktree(self):
        self.run_hook(build_env())

        self.assertEqual(self.queries, [[HERDR_BIN, "workspace", "get", WORKSPACE_ID]])
        self.assertEqual(self.spawned, ["ログイン画面のバグを直したい"])

    def test_skips_outside_herdr(self):
        env = build_env()
        del env["HERDR_WORKSPACE_ID"]

        self.run_hook(env)

        self.assertEqual(self.queries, [])
        self.assertEqual(self.spawned, [])

    def test_skips_main_checkout(self):
        self.workspace = workspace_json(label="datahub", is_linked_worktree=False)

        self.run_hook(build_env())

        self.assertEqual(self.spawned, [])

    def test_skips_workspace_already_renamed(self):
        self.workspace = workspace_json(label="ログイン修正")

        self.run_hook(build_env())

        self.assertEqual(self.spawned, [])

    def test_skips_workspace_without_worktree_info(self):
        self.workspace = json.dumps(
            {"result": {"workspace": {"workspace_id": WORKSPACE_ID, "label": "x"}}}
        )

        self.run_hook(build_env())

        self.assertEqual(self.spawned, [])

    def test_skips_blank_prompt(self):
        self.run_hook(build_env(), prompt="  \n")

        self.assertEqual(self.queries, [])
        self.assertEqual(self.spawned, [])


class CleanTitleTest(unittest.TestCase):
    def test_strips_whitespace_and_quotes(self):
        self.assertEqual(hook.clean_title(" 「ログイン修正」\n"), "ログイン修正")

    def test_ignores_surrounding_blank_lines(self):
        self.assertEqual(hook.clean_title("\nログイン修正\n"), "ログイン修正")

    def test_truncates_long_title(self):
        title = hook.clean_title("あ" * 50)

        self.assertEqual(len(title), hook.MAX_TITLE_LENGTH)

    def test_returns_empty_for_blank_output(self):
        self.assertEqual(hook.clean_title("  \n"), "")

    def test_rejects_multiline_title(self):
        self.assertEqual(hook.clean_title("ログイン修正\n補足"), "")

    def test_rejects_title_with_tags(self):
        self.assertEqual(hook.clean_title('<invoke name="Skill">'), "")


def structured_output(title):
    return json.dumps({"type": "result", "structured_output": {"title": title}})


class RenameWithTitleTest(unittest.TestCase):
    def setUp(self):
        self.generated = []
        self.renamed = []
        self.output = structured_output("ログイン修正")

    def generate(self, command, prompt, env):
        self.generated.append((command, prompt, env))
        return self.output

    def run_rename(self, env):
        hook.rename_with_title(env, "ログインのバグ", self.generate, self.renamed.append)

    def option_value(self, command, option):
        return command[command.index(option) + 1]

    def test_renames_workspace_with_structured_title(self):
        self.run_rename(build_env())

        self.assertEqual(
            self.renamed,
            [[HERDR_BIN, "workspace", "rename", WORKSPACE_ID, "ログイン修正"]],
        )

    def test_passes_prompt_wrapped_in_request_tags(self):
        self.run_rename(build_env())

        command, prompt, _ = self.generated[0]
        self.assertEqual(command[:4], ["claude", "-p", "--model", hook.TITLE_MODEL])
        self.assertEqual(prompt, "<request>\nログインのバグ\n</request>")

    def test_ignores_user_settings_to_keep_hooks_and_plugins_out(self):
        self.run_rename(build_env())

        command, _, _ = self.generated[0]
        self.assertEqual(self.option_value(command, "--setting-sources"), "")

    def test_constrains_output_to_title_schema(self):
        self.run_rename(build_env())

        command, _, _ = self.generated[0]
        self.assertEqual(self.option_value(command, "--output-format"), "json")
        self.assertEqual(
            json.loads(self.option_value(command, "--json-schema")),
            {
                "type": "object",
                "properties": {"title": {"type": "string"}},
                "required": ["title"],
                "additionalProperties": False,
            },
        )

    def test_hides_herdr_from_title_model_to_avoid_recursion(self):
        self.run_rename(build_env())

        _, _, env = self.generated[0]
        self.assertEqual(env, {"PATH": "/usr/bin"})

    def test_does_not_rename_when_title_is_empty(self):
        self.output = structured_output("  ")

        self.run_rename(build_env())

        self.assertEqual(self.renamed, [])

    def test_does_not_rename_when_output_is_not_json(self):
        self.output = "ログイン修正\n"

        self.run_rename(build_env())

        self.assertEqual(self.renamed, [])

    def test_does_not_rename_without_structured_output(self):
        self.output = json.dumps({"type": "result", "result": "ログイン修正"})

        self.run_rename(build_env())

        self.assertEqual(self.renamed, [])

    def test_does_not_rename_when_title_is_not_string(self):
        self.output = json.dumps({"structured_output": {"title": 123}})

        self.run_rename(build_env())

        self.assertEqual(self.renamed, [])

    def test_does_not_rename_when_output_is_json_array(self):
        self.output = json.dumps(["ログイン修正"])

        self.run_rename(build_env())

        self.assertEqual(self.renamed, [])

    def test_does_not_rename_tool_call_like_title(self):
        self.output = structured_output('<invoke name="Skill">')

        self.run_rename(build_env())

        self.assertEqual(self.renamed, [])

    def test_does_not_rename_multiline_title(self):
        self.output = structured_output("PR調査\nのタイトルを出力します")

        self.run_rename(build_env())

        self.assertEqual(self.renamed, [])


if __name__ == "__main__":
    unittest.main()
