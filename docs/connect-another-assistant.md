# Use the tools from another assistant

The tools are a standard MCP server, so any MCP client can call them. Build the database first
(`uv run python -m pipeline.build`), then add this to the client's MCP configuration and replace the
folder:

```json
{
  "mcpServers": {
    "p2p-process-mining": {
      "command": "uv",
      "args": ["--directory", "/path/to/p2p-process-agent", "run", "python", "-m", "mcp_server.server"]
    }
  }
}
```

Then ask: "What is the median wait from booking an invoice to clearing it?"

The assistant's own model sees the tool results, but no user IDs. It cannot save a proposal, because
that needs an approval a person gives in this project's own app or terminal.

Over a network, start the server with `--http` and a token of at least 24 characters in
`P2P_MCP_TOKEN`. Calls without the token are refused.

## One tool more than planned

The plan named ten tools. None of them covered assumed lateness, completion, rework, automation or
the weekday of clearing, although questions about them are expected. `key_figures` answers those five
from the same tested metrics, so nobody has to fall back to free SQL.
