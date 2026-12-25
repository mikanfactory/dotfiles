# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository Overview

This is a personal dotfiles repository managed by [chezmoi](https://www.chezmoi.io/). The repository uses chezmoi's template system to support multiple machines (mac-mini, macbook-air) with machine-specific configurations.

## Key Architecture Patterns

### Chezmoi Source Directory Structure

- `.chezmoiroot` file specifies `home/` as the source directory
- All dotfiles are located in `home/` directory, not at the repository root
- Template files use `.tmpl` extension (e.g., `dot_gitconfig.tmpl`)
- Private files use `private_` prefix (e.g., `home/dot_config/zed/private_settings.json`)
- Dot prefix `dot_` converts to `.` in target location (e.g., `dot_zshrc` → `~/.zshrc`)

### Machine ID System

The repository uses a `machineId` variable for machine-specific configurations:

- `mac-mini`
- `macbook-air`

Machine ID is configured in:
- `home/.chezmoi.toml.tmpl` - Prompts for machineId (and the Obsidian vault directory) on first init

It is read by:
- `home/dot_config/zsh/rc/local_env.sh.tmpl` - Machine-specific environment variables
- `home/dot_config/mise/config.toml.tmpl` - mise configuration

### Automated Setup Scripts

Scripts in `home/.chezmoiscripts/` run automatically during `chezmoi apply`. `run_once_before_*` runs before files are written and `run_once_after_*` runs after. List the directory for the current set.

### Claude Code Configuration (`dot_claude/`)

The `dot_claude/` directory contains Claude Code settings and is mapped to `~/.claude/`:

```
home/dot_claude/
├── settings.base.json     # Base settings
├── modify_settings.json   # chezmoi modify script for ~/.claude/settings.json
├── CLAUDE.md              # User-level guidelines (loaded in every project)
├── agents/                # Specialized AI agents
├── skills/                # Reusable workflow skills
├── hooks/                 # Hook scripts
└── rules/                 # Additional rule files
```

## Common Commands

### Chezmoi Operations

```bash
# Preview changes
chezmoi diff

# Apply changes to home directory
chezmoi apply

# Update from remote and apply
chezmoi update

# List managed files
chezmoi managed
```

### Package Management with Brewfile

```bash
# Install packages from Brewfile
brew bundle --file=home/Brewfile

# Update Brewfile with currently installed packages
brew bundle dump --file=home/Brewfile --force

# Check if all Brewfile packages are installed
brew bundle check --file=home/Brewfile

# Remove packages not in Brewfile (dry run)
brew bundle cleanup --file=home/Brewfile --dry-run
```

### Git Workflow for Dotfiles

Edit in `~/code/dotfiles` or one of its worktrees. chezmoi itself reads from a separate clone, `~/.local/share/chezmoi`, so do not edit that clone (`chezmoi edit` does). A change reaches the home directory only after it is on `main` and `chezmoi update` has pulled it:

```bash
cd ~/code/dotfiles
# Make changes to files in home/
git add -A
git commit -m "Update configuration"
git push
```

## Important Notes

- Inside the repository, the chezmoi source root is `home/`, not the repository root
- When adding new dotfiles, place them in `home/` directory with proper naming (e.g., `dot_filename`)
- Template files can use `{{ .machineId }}` to conditionally include machine-specific configurations
- Files listed in `home/.chezmoiignore` are not managed by chezmoi
- On new machine setup: `chezmoi init --apply mikanfactory/dotfiles`

## コミット後の手順

- このリポジトリで commit を依頼されたら、続けて `git push` と `chezmoi update` まで実行し、それぞれの結果を報告する
