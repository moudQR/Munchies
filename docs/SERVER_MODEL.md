# The model on our GPU server (decision D21)

Only the model moves. The Gradio app, both MCP servers, faster-whisper, Kokoro, `profiles.db` and the pantry stay on the laptop. The server runs Ollama and nothing else of ours. Everything here is **(outside the slides)**; the defense version is `docs/OUTSIDE_THE_COURSE.md` §27.

## What reaches the server

Every prompt: the question (a voice transcript too), the allergies and diets in the prompt, retrieved evidence and tool results. Raw audio never leaves the laptop: Whisper runs there. Whoever runs the server can read what reaches it, so the team has to trust that person; use the test profile for anyone else's data.

## On the server, once

1. Install Ollama (Windows installer, or `curl -fsSL https://ollama.com/install.sh | sh` on Linux). Leave `OLLAMA_HOST` unset: Ollama then listens on the server's own `127.0.0.1:11434` only. Never set it to `0.0.0.0`: Ollama has no login, so anyone on that network could use, pull or delete models.
2. `ollama pull qwen3.5:4b`, the tag in `config.yaml`. Every reported number comes from it (D18). A bigger model (`qwen3.5:9b`) is fine for trying things, never for a reported number without saying so.
3. An SSH server that accepts keys and nothing else:
   - Windows: Settings → System → Optional features → add **OpenSSH Server**, then in an admin PowerShell `Start-Service sshd; Set-Service sshd -StartupType Automatic`. The config is `C:\ProgramData\ssh\sshd_config`.
   - Linux: `sudo apt install openssh-server`. The config is `/etc/ssh/sshd_config`.
   - On the laptop `ssh-keygen -t ed25519`; put the `.pub` file's line in the server account's `~/.ssh/authorized_keys` (for an admin account on Windows: `C:\ProgramData\ssh\administrators_authorized_keys`).
   - In `sshd_config` set all three, then restart sshd:
     ```
     PasswordAuthentication no
     KbdInteractiveAuthentication no
     AuthenticationMethods publickey
     ```
     `PasswordAuthentication no` alone isn't enough: with keyboard-interactive login on (PAM on Linux), sshd can still ask for a password.
   - Check what sshd really uses: `sudo sshd -T | grep -Ei "passwordauthentication|kbdinteractiveauthentication|authenticationmethods"` (Windows, admin: `sshd -T | findstr /i "authentication"`) must show `no`, `no`, `publickey`. Do this before any port is opened to the internet.
4. Check on the server: `curl http://127.0.0.1:11434/api/tags` lists `qwen3.5:4b`.

## Reaching the server

- Same home network: the server's LAN address.
- Different networks: the router at the server forwards one outside port to the server's port 22 (only after the check in step 3), or a VPN you run yourselves (WireGuard). Tailscale is easier, but its coordination service is hosted (the traffic itself goes straight between the two machines); D21 doesn't need it.
- School networks often block SSH. Try it from the defense room beforehand.

## On the laptop, each session

```
ssh -o ExitOnForwardFailure=yes -N -L 127.0.0.1:11435:127.0.0.1:11434 <user>@<server>
```

Leave that window open. `-L 127.0.0.1:11435:127.0.0.1:11434` means: whatever the laptop sends to its own `127.0.0.1:11435` comes out on the server's `127.0.0.1:11434`, encrypted on the way. `-N` runs no command on the server. `ExitOnForwardFailure=yes` makes ssh quit if port 11435 is already taken, for example by an older tunnel still open: without it ssh stays connected, and the app would talk to whatever holds the port. Port 11435, so the laptop's own Ollama can keep 11434 as the fallback.

`config.local.yaml` (gitignored; the server's address and user never go in the repo). Merge these keys into its `runtime:` section if it already has one:

```yaml
runtime:
  provider: ollama  # a hosted provider here would send typed turns past the tunnel; the app refuses to start then
  ollama_url: http://127.0.0.1:11435
  model_server: gpu-server  # any short name; demo_check, e3_routing and voice_check write it into their run folder
```

Then restart the app: a running app keeps the model client it started with.

Back to the laptop's model: set `ollama_url: http://127.0.0.1:11434` and `model_server: null` (or delete the whole `runtime:` section if nothing else is in it: an empty `runtime:` key wipes the shared settings and the app won't start), then restart the app.

Check: `curl http://127.0.0.1:11435/api/tags` on the laptop, start both MCP servers, then `python eval/demo_check.py --label demo_check_server`.

## What the code guarantees, and what it doesn't

- **In code:**
  - A voice turn, and every later turn of its thread, only goes to an Ollama URL on `127.0.0.1` with no `-cloud` model (`llm.is_local`).
  - The app refuses to start (`llm.runtime_problem`) when `model_server` is set with a hosted provider, when `ollama_url` is a network address (Ollama has no login, so it is only ever reached on 127.0.0.1), or when `ollama_url` is a local port other than 11434 (a tunnel) without `model_server`.
  - No proxy sees the prompts (`trust_env=False`), and no `OLLAMA_API_KEY` set on the laptop goes through the tunnel: the client drops any `Authorization` header before a request leaves.
  - A model call that gets no answer for `limits.max_turn_seconds` ends as "runtime down" instead of holding the conversation. That's a limit per model call, not for the whole turn.
  - E7 runs only against the laptop's own Ollama (`127.0.0.1:11434`, no `model_server`; `llm.on_laptop`); the voice check then records the laptop's VRAM (Whisper only) as `vram_laptop_stt_only_mb` and leaves the LLM fields empty.
- **Not in code:** that the tunnel really ends at our server. `is_local` sees `127.0.0.1` either way; "only our named server" is a team rule (D21), and `model_server` is what we wrote down, not something the code can check.
- **Results:** the same tag on another GPU gives slightly different answers (temperature 0 isn't fully deterministic on a GPU, OUTSIDE §3). Compare runs with the same `model_server`. Every number reported up to 8 Dec comes from the laptop.
- **E7** is a laptop benchmark: it reads the laptop's GPU and runs the whole graph, which needs the Chroma index and both MCP servers, and those stay on the laptop. Measuring the server's GPU would need a separate model-only timing script, which we haven't written.
- **The demo** needs the network when the model is on the server. Keep the laptop's own Ollama with `qwen3.5:4b` ready as the fallback, and do the Wi-Fi-off check on the laptop's model.
